# The BOS host: one EC2 instance running the Docker Compose stack, shaped like today's hand-built servers
# (BOS docs/DEV-SERVER.md, docs/AWS-ACCESS.md). Adapted from the Week 1 host module; the security group now lives in
# modules/security and the Docker data in modules/storage (attached and mounted here).
#   - SSM Session Manager only: no SSH key, no port 22 (modules/security opens only 80 and 443).
#   - An Elastic IP, so the address and its sslip.io hostname survive a stop and start.
#   - A role that reads only this environment's SSM prefix.
#   - /opt/salesops-v15/local/server.env naming BOS_ENV, BOS_SSM_PREFIX and SERVER_HOSTNAME, which the deploy
#     script and env-from-ssm.py read to tell this server apart from prod.
# What Terraform does not do: deploy BOS itself. modules/app-deploy ships an SSM document that checks the host and hands
# off to deploy/aws/salesops-v15-deploy.sh, which needs the four service repos (not in the bootcamp zip).

data "aws_partition" "current" {}

# Canonical's public parameter: the current Ubuntu 24.04 AMI. Read once at create time; see ignore_changes below.
data "aws_ssm_parameter" "ubuntu" {
  count = var.ami_id == null ? 1 : 0
  name  = "/aws/service/canonical/ubuntu/server/24.04/stable/current/${var.architecture}/hvm/ebs-gp3/ami-id"
}

locals {
  ami_id = coalesce(var.ami_id, try(nonsensitive(data.aws_ssm_parameter.ubuntu[0].value), null))
  # <ip-with-dashes>.sslip.io, as today: a real name for Caddy's certificate with no DNS zone to manage.
  hostname = "${replace(aws_eip.this.public_ip, ".", "-")}.sslip.io"
}

# ---------- identity ----------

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
  name                 = "${var.name}-host-role"
  description          = "BOS ${var.name} host: SSM sessions and its own parameters, nothing else"
  assume_role_policy   = data.aws_iam_policy_document.assume.json
  permissions_boundary = var.permissions_boundary_arn

  tags = var.tags
}

# Session Manager instead of SSH (docs/AWS-ACCESS.md, "Known gotchas").
resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.host.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "parameters" {
  name   = "read-own-parameters"
  role   = aws_iam_role.host.id
  policy = var.parameter_read_policy_json
}

# Further least-privilege grants, such as reading release bundles (modules/artifacts). A map, so the keys are known
# at plan time even when the policies are not (count on an unknown value fails the plan: D50).
resource "aws_iam_role_policy" "additional" {
  for_each = var.additional_policies

  name   = each.key
  role   = aws_iam_role.host.id
  policy = each.value
}

resource "aws_iam_instance_profile" "host" {
  name = "${var.name}-host"
  role = aws_iam_role.host.name

  tags = var.tags
}

# ---------- the instance ----------

# Allocated before the instance, so the instance's user data can name its own hostname without a cycle.
resource "aws_eip" "this" {
  domain = "vpc"
  tags   = merge(var.tags, { Name = "${var.name}-host" })
}

resource "aws_instance" "host" {
  #checkov:skip=CKV_AWS_88:Public IP by design: one host, no NAT Gateway or load balancer (README "Why no NAT", D2); the security group admits only 80/443 and there is no SSH.
  ami                     = local.ami_id
  instance_type           = var.instance_type
  subnet_id               = var.subnet_id
  vpc_security_group_ids  = var.security_group_ids
  iam_instance_profile    = aws_iam_instance_profile.host.name
  monitoring              = var.detailed_monitoring
  ebs_optimized           = true
  disable_api_termination = var.termination_protection

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required" # IMDSv2 only
    # Hop limit 1: containers on the Docker bridge are one hop further away and cannot reach the instance metadata,
    # so a compromised container cannot borrow the host role (which reads every secret of this environment).
    http_put_response_hop_limit = 1
    instance_metadata_tags      = "disabled"
  }

  root_block_device {
    volume_type           = "gp3"
    volume_size           = var.root_volume_size_gb
    encrypted             = true
    kms_key_id            = var.kms_key_arn
    delete_on_termination = true
    tags                  = merge(var.tags, { Name = "${var.name}-host-root", Snapshot = var.snapshot_tag_value })
  }

  user_data = templatefile("${path.module}/templates/user-data.sh.tftpl", {
    bos_env         = var.bos_env
    ssm_prefix      = var.ssm_prefix
    server_hostname = local.hostname
    swap_size_gb    = var.swap_size_gb
    uv_version      = var.uv_version
    compose_overlay = var.sandbox_compose_overlay
    # Nitro exposes an EBS volume as /dev/disk/by-id/nvme-Amazon_Elastic_Block_Store_vol<id without the dash>.
    data_volume_serial = var.attach_data_volume ? replace(coalesce(var.data_volume_id, "missing"), "-", "") : ""
  })
  user_data_replace_on_change = false

  tags = merge(var.tags, { Name = "${var.name}-host", Snapshot = var.snapshot_tag_value })

  lifecycle {
    # The AMI is looked up as "current"; without this every new Ubuntu release would plan a replacement of the host,
    # and with it the Postgres volume. Rebuild on a new AMI deliberately (taint or -replace), never by drift.
    ignore_changes = [ami, user_data]
  }
}

resource "aws_eip_association" "this" {
  allocation_id = aws_eip.this.id
  instance_id   = aws_instance.host.id
}

# The data volume (modules/storage). The user data waits for it, formats it once and mounts it at /var/lib/docker
# before Docker starts. Stopping before detaching keeps Postgres from being cut off mid-write at teardown.
resource "aws_volume_attachment" "data" {
  # A plain flag, not "data_volume_id != null": the volume's ID is unknown until apply, and count must be known at plan.
  count = var.attach_data_volume ? 1 : 0

  device_name                    = "/dev/sdf"
  volume_id                      = var.data_volume_id
  instance_id                    = aws_instance.host.id
  stop_instance_before_detaching = true

  lifecycle {
    precondition {
      condition     = var.data_volume_id != null
      error_message = "attach_data_volume = true needs data_volume_id (modules/storage volume_id)."
    }
  }
}
