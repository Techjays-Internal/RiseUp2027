# One Graviton EC2 host that runs an application's Docker Compose stack from a source bundle in S3.
# No SSH: access is through SSM Session Manager; the .env comes from SSM parameters under /<name>/.

data "aws_partition" "current" {}
data "aws_region" "current" {}
data "aws_caller_identity" "current" {}

# aws_instance needs an AMI ID, not "resolve:ssm:..." (see ec2-instance/ami.tf), so resolve it here.
data "aws_ssm_parameter" "ami" {
  name = var.ami_ssm_parameter
}

locals {
  partition = data.aws_partition.current.partition
  region    = data.aws_region.current.region
  account   = data.aws_caller_identity.current.account_id

  # The host may read every object under the bundle key's prefix (or the key itself at the bucket root).
  bundle_parts  = split("/", var.bundle_key)
  bundle_prefix = length(local.bundle_parts) > 1 ? "${join("/", slice(local.bundle_parts, 0, length(local.bundle_parts) - 1))}/*" : var.bundle_key

  log_group_name = "/ec2-compose-host/${var.name}"

  ingress = { for pair in setproduct(var.ingress_ports, var.allowed_cidrs) : "${pair[0]}-${pair[1]}" => { port = pair[0], cidr = pair[1] } }

  compose_args = join(" ", concat(
    [for f in var.compose_files : "-f '${f}'"],
    [for p in var.compose_profiles : "--profile '${p}'"],
  ))

  user_data = templatefile("${path.module}/templates/bootstrap.sh.tftpl", {
    name                 = var.name
    region               = local.region
    bundle_bucket        = var.bundle_bucket
    bundle_key           = var.bundle_key
    compose_workdir      = var.compose_workdir
    bundle_wait_attempts = 90
    compose_args         = local.compose_args
    pre_up_commands      = var.pre_up_commands
    post_up_commands     = var.post_up_commands
    swap_size_gb         = var.swap_size_gb
    compose_version      = var.compose_version
    buildx_version       = var.buildx_version
    cloudwatch_logs      = var.cloudwatch_logs_enabled
    log_group_name       = local.log_group_name
  })
}

# ---------------------------------------------------------------- network

resource "aws_security_group" "this" {
  name        = "${var.name}-compose-host"
  description = "Compose host ${var.name}: app ports from allowed CIDRs only, no SSH"
  vpc_id      = var.vpc_id
  tags        = merge(var.tags, { Name = "${var.name}-compose-host" })
}

resource "aws_vpc_security_group_ingress_rule" "app" {
  for_each          = local.ingress
  security_group_id = aws_security_group.this.id
  description       = "App port ${each.value.port} from an allowed CIDR"
  ip_protocol       = "tcp"
  from_port         = each.value.port
  to_port           = each.value.port
  cidr_ipv4         = each.value.cidr
  tags              = var.tags
}

# The host builds images and pulls packages, base images and plugins over HTTPS (and HTTP for a few
# package mirrors). Nothing else may leave the host: AWS DNS (VPC resolver) and time sync
# (169.254.169.123) are not filtered by security groups, so they need no rule (CKV_AWS_382).
resource "aws_vpc_security_group_egress_rule" "web" {
  for_each          = toset([for p in var.egress_ports : tostring(p)])
  security_group_id = aws_security_group.this.id
  description       = "Outbound TCP ${each.value} (package, image and plugin downloads, AWS APIs)"
  ip_protocol       = "tcp"
  from_port         = tonumber(each.value)
  to_port           = tonumber(each.value)
  cidr_ipv4         = "0.0.0.0/0"
  tags              = var.tags
}

# ---------------------------------------------------------------- instance role

resource "aws_iam_role" "this" {
  name = substr("${var.name}-compose-host", 0, 64)
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" } }]
  })
  tags = var.tags
}

# Session Manager (shell, Run Command, port forwarding) instead of SSH keys.
resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.this.name
  policy_arn = "arn:${local.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy_attachment" "cloudwatch_agent" {
  count      = var.cloudwatch_logs_enabled ? 1 : 0
  role       = aws_iam_role.this.name
  policy_arn = "arn:${local.partition}:iam::aws:policy/CloudWatchAgentServerPolicy"
}

resource "aws_iam_role_policy" "app" {
  name = "app-bootstrap"
  role = aws_iam_role.this.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [
        {
          Sid      = "ReadSourceBundle"
          Effect   = "Allow"
          Action   = ["s3:GetObject"]
          Resource = ["arn:${local.partition}:s3:::${var.bundle_bucket}/${local.bundle_prefix}"]
        },
        {
          Sid    = "ReadAppParameters"
          Effect = "Allow"
          Action = ["ssm:GetParametersByPath", "ssm:GetParameters", "ssm:GetParameter"]
          Resource = [
            "arn:${local.partition}:ssm:${local.region}:${local.account}:parameter/${var.name}",
            "arn:${local.partition}:ssm:${local.region}:${local.account}:parameter/${var.name}/*",
          ]
        },
      ],
      var.kms_key_arn == null ? [] : [{
        Sid      = "DecryptWithAppKey"
        Effect   = "Allow"
        Action   = ["kms:Decrypt"]
        Resource = [var.kms_key_arn]
      }],
    )
  })
}

resource "aws_iam_instance_profile" "this" {
  name = substr("${var.name}-compose-host", 0, 128)
  role = aws_iam_role.this.name
  tags = var.tags
}

resource "aws_cloudwatch_log_group" "bootstrap" {
  count             = var.cloudwatch_logs_enabled ? 1 : 0
  name              = local.log_group_name
  retention_in_days = var.log_retention_days
  kms_key_id        = var.kms_key_arn
  tags              = var.tags
}

# ---------------------------------------------------------------- host

resource "aws_instance" "this" {
  ami                         = nonsensitive(data.aws_ssm_parameter.ami.value)
  instance_type               = var.instance_type
  subnet_id                   = var.subnet_id
  vpc_security_group_ids      = [aws_security_group.this.id]
  iam_instance_profile        = aws_iam_instance_profile.this.name
  associate_public_ip_address = var.associate_public_ip
  monitoring                  = var.detailed_monitoring
  disable_api_termination     = var.termination_protection
  ebs_optimized               = true
  user_data_base64            = base64gzip(local.user_data)
  user_data_replace_on_change = var.user_data_replace_on_change

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required" # IMDSv2 only
    http_put_response_hop_limit = 2          # containers on the host can reach IMDS through docker0
    instance_metadata_tags      = "disabled"
  }

  root_block_device {
    volume_size           = var.root_volume_size
    volume_type           = "gp3"
    encrypted             = true
    kms_key_id            = var.kms_key_arn
    delete_on_termination = true
    tags                  = merge(var.tags, { Name = var.name })
  }

  tags = merge(var.tags, { Name = var.name })

  # The AMI parameter moves to each new Amazon Linux release; do not replace a running host for it.
  lifecycle {
    ignore_changes = [ami]
  }

  depends_on = [aws_iam_role_policy.app, aws_iam_role_policy_attachment.ssm, aws_cloudwatch_log_group.bootstrap]
}

resource "aws_eip" "this" {
  count    = var.eip_enabled ? 1 : 0
  domain   = "vpc"
  instance = aws_instance.this.id
  tags     = merge(var.tags, { Name = var.name })
}
