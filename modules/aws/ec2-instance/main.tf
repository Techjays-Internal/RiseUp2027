locals {
  # Default bootstrap: install Docker and run the application container on app_port.
  container_user_data = var.container_image == null ? null : <<-EOT
    #!/bin/bash
    set -euo pipefail
    dnf install -y docker || yum install -y docker
    systemctl enable --now docker
    IMAGE="${var.container_image}"
    # Private ECR images need a registry login first ("no basic auth credentials" otherwise, 2026-12-05).
    if echo "$IMAGE" | grep -q '\.dkr\.ecr\.'; then
      REG="$(echo "$IMAGE" | cut -d/ -f1)"
      REGION="$(echo "$REG" | cut -d. -f4)"
      for i in 1 2 3 4 5; do aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "$REG" && break; sleep 10; done
    fi
    for i in 1 2 3 4 5; do docker pull "$IMAGE" && break; sleep 10; done
    docker run -d --restart always --name app -p ${var.app_port}:${var.app_port} "$IMAGE"
  EOT
  user_data           = coalesce(var.user_data, local.container_user_data, "#!/bin/bash\ntrue\n")
}

data "aws_vpc" "this" {
  id = var.vpc_id
}

data "aws_partition" "current" {}

resource "aws_security_group" "this" {
  name        = "${var.name}-instance"
  description = "Instance ${var.name}: app port from inside the VPC only"
  vpc_id      = var.vpc_id
  tags        = var.tags
}

resource "aws_vpc_security_group_ingress_rule" "app" {
  count             = var.app_port == null ? 0 : 1
  security_group_id = aws_security_group.this.id
  description       = "Application port from inside the VPC"
  ip_protocol       = "tcp"
  from_port         = var.app_port
  to_port           = var.app_port
  cidr_ipv4         = data.aws_vpc.this.cidr_block
}

resource "aws_vpc_security_group_egress_rule" "https" {
  security_group_id = aws_security_group.this.id
  description       = "HTTPS for package and image downloads"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_iam_role" "this" {
  name = substr("${var.name}-instance", 0, 64)
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" } }]
  })
  tags = var.tags
}

# Session Manager access instead of SSH keys (no inbound port 22).
resource "aws_iam_role_policy_attachment" "ssm" {
  count      = var.enable_ssm ? 1 : 0
  role       = aws_iam_role.this.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# Read-only pull access for the container image in ECR (the boot script logs in and pulls).
resource "aws_iam_role_policy_attachment" "ecr_read" {
  count      = var.container_image == null ? 0 : 1
  role       = aws_iam_role.this.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
}

resource "aws_iam_instance_profile" "this" {
  name = substr("${var.name}-instance", 0, 128)
  role = aws_iam_role.this.name
  tags = var.tags
}

resource "aws_instance" "this" {
  ami                         = local.ami_id
  instance_type               = var.instance_type
  subnet_id                   = var.subnet_id
  vpc_security_group_ids      = concat([aws_security_group.this.id], var.additional_security_group_ids)
  iam_instance_profile        = aws_iam_instance_profile.this.name
  associate_public_ip_address = var.associate_public_ip
  monitoring                  = true
  ebs_optimized               = true
  user_data                   = local.user_data
  user_data_replace_on_change = true

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required" # IMDSv2 only
    http_put_response_hop_limit = 2
  }

  # Encrypted gp3 root volume. Disable only on emulators whose AMIs carry no block-device mappings.
  dynamic "root_block_device" {
    for_each = var.configure_root_volume ? [1] : []
    content {
      volume_size           = var.root_volume_size
      volume_type           = "gp3"
      encrypted             = true
      kms_key_id            = var.kms_key_arn
      delete_on_termination = true
    }
  }

  tags = merge(var.tags, { Name = var.name })
}
