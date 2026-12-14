data "aws_region" "current" {}
data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

# Latest Amazon Linux 2023 for arm64 (the Brain's image is linux/arm64). Looked up, never hard-coded.
data "aws_ssm_parameter" "ami" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"
}

locals {
  hostname  = "${replace(aws_eip.this.public_ip, ".", "-")}.sslip.io"
  param_arn = "arn:${data.aws_partition.current.partition}:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${var.ssm_prefix}"
  host_tags = merge(var.tags, { Name = var.name })
  disk_tags = merge(var.tags, { Name = "${var.name}-root", Snapshot = var.name })
}

# ---------------------------------------------------------------- access: SSM only

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "host" {
  name               = "${var.name}-host"
  assume_role_policy = data.aws_iam_policy_document.assume.json
  tags               = var.tags
}

resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.host.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy_attachment" "cloudwatch_agent" {
  role       = aws_iam_role.host.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/CloudWatchAgentServerPolicy"
}

# The host reads its own settings prefix and nothing else (today: /salesops-dev/ for dev, never /salesops-v15/).
data "aws_iam_policy_document" "params" {
  statement {
    sid       = "ReadOwnPrefix"
    actions   = ["ssm:GetParametersByPath", "ssm:GetParameters", "ssm:GetParameter"]
    resources = [local.param_arn, "${local.param_arn}/*"]
  }
  statement {
    sid       = "DecryptViaSsmOnly"
    actions   = ["kms:Decrypt"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${data.aws_region.current.region}.amazonaws.com"]
    }
  }
}

# Release bundles: read its own <name>/ folder of the artifacts bucket, nothing else.
data "aws_iam_policy_document" "artifacts" {
  count = var.artifact_bucket_arn == null ? 0 : 1
  statement {
    sid       = "ReadOwnReleases"
    actions   = ["s3:GetObject"]
    resources = ["${var.artifact_bucket_arn}/${var.name}/*"]
  }

  # Incident evidence for the triage agent (agentops/): write-only, own evidence/ folder only.
  dynamic "statement" {
    for_each = var.evidence_upload ? [1] : []
    content {
      sid       = "WriteOwnEvidence"
      actions   = ["s3:PutObject"]
      resources = ["${var.artifact_bucket_arn}/${var.name}/evidence/*"]
    }
  }
}

resource "aws_iam_role_policy" "artifacts" {
  count  = var.artifact_bucket_arn == null ? 0 : 1
  name   = "read-own-releases"
  role   = aws_iam_role.host.id
  policy = data.aws_iam_policy_document.artifacts[0].json
}

resource "aws_iam_role_policy" "params" {
  name   = "read-own-ssm-prefix"
  role   = aws_iam_role.host.id
  policy = data.aws_iam_policy_document.params.json
}

resource "aws_iam_instance_profile" "host" {
  name = "${var.name}-host"
  role = aws_iam_role.host.name
  tags = var.tags
}

# ---------------------------------------------------------------- network exposure: Caddy only

resource "aws_security_group" "host" {
  name        = "${var.name}-host"
  description = "BOS host: HTTPS and HTTP (ACME) in through Caddy, nothing else. No SSH: SSM only."
  vpc_id      = var.vpc_id
  tags        = merge(var.tags, { Name = "${var.name}-host" })
}

resource "aws_vpc_security_group_ingress_rule" "web" {
  for_each = { for p in setproduct(var.ingress_cidrs, [
    { port = 80, proto = "tcp", why = "HTTP, for ACME challenges and the redirect to HTTPS" },
    { port = 443, proto = "tcp", why = "HTTPS (Caddy)" },
    { port = 443, proto = "udp", why = "HTTP/3 (Caddy)" },
  ]) : "${p[1].proto}-${p[1].port}-${p[0]}" => { cidr = p[0], rule = p[1] } }

  security_group_id = aws_security_group.host.id
  cidr_ipv4         = each.value.cidr
  ip_protocol       = each.value.rule.proto
  from_port         = each.value.rule.port
  to_port           = each.value.rule.port
  description       = each.value.rule.why
  tags              = var.tags
}

resource "aws_vpc_security_group_egress_rule" "all" {
  security_group_id = aws_security_group.host.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
  description       = "Outbound: image pulls, git, SSM, model APIs"
  tags              = var.tags
}

# ---------------------------------------------------------------- the host

resource "aws_eip" "this" {
  domain = "vpc"
  tags   = merge(var.tags, { Name = var.name })
}

resource "aws_instance" "this" {
  #checkov:skip=CKV_AWS_126:Accepted by the lead 2026-12-02 (policy/EXCEPTIONS.md): per-environment choice; dev off for cost, staging on.
  ami                     = data.aws_ssm_parameter.ami.value
  instance_type           = var.instance_type
  subnet_id               = var.subnet_id
  vpc_security_group_ids  = [aws_security_group.host.id]
  iam_instance_profile    = aws_iam_instance_profile.host.name
  ebs_optimized           = true
  monitoring              = var.detailed_monitoring
  disable_api_termination = var.termination_protection

  metadata_options {
    http_tokens                 = "required" # IMDSv2 only
    http_put_response_hop_limit = 1          # containers can't reach the instance's credentials
    http_endpoint               = "enabled"
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.root_volume_gb
    encrypted             = true
    kms_key_id            = var.kms_key_arn
    delete_on_termination = true
    tags                  = local.disk_tags
  }

  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    bos_env     = var.bos_env
    ssm_prefix  = var.ssm_prefix
    hostname    = local.hostname
    swap_gb     = var.swap_gb
    compose_ver = var.compose_version
    name        = var.name
  })
  user_data_replace_on_change = false

  tags = local.host_tags

  lifecycle {
    # A newer AMI or edited boot script must not replace a host that holds data. Rebuild on purpose instead.
    ignore_changes = [ami, user_data]
  }
}

resource "aws_eip_association" "this" {
  instance_id   = aws_instance.this.id
  allocation_id = aws_eip.this.id
}
