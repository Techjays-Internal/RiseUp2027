# App Runner service running one stateless web container from a private ECR image.
# Secrets reach the container only as Secrets Manager / SSM ARNs that the instance role may read.

data "aws_partition" "current" {}

locals {
  partition = data.aws_partition.current.partition

  secret_arns = values(var.runtime_environment_secrets)
  # Secrets Manager references may carry a JSON key suffix (arn:...:secret:name:key:stage:version);
  # IAM needs the secret ARN itself (the first seven colon-separated fields).
  secretsmanager_arns = distinct([for a in local.secret_arns : join(":", slice(split(":", a), 0, 7)) if strcontains(a, ":secretsmanager:")])
  ssm_parameter_arns  = distinct([for a in local.secret_arns : a if strcontains(a, ":ssm:")])

  instance_policy_statements = concat(
    length(local.secretsmanager_arns) == 0 ? [] : [{
      Sid      = "ReadServiceSecrets"
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = local.secretsmanager_arns
    }],
    length(local.ssm_parameter_arns) == 0 ? [] : [{
      Sid      = "ReadServiceParameters"
      Effect   = "Allow"
      Action   = ["ssm:GetParameters"]
      Resource = local.ssm_parameter_arns
    }],
    var.kms_key_arn == null || length(local.secret_arns) == 0 ? [] : [{
      Sid      = "DecryptServiceSecrets"
      Effect   = "Allow"
      Action   = ["kms:Decrypt"]
      Resource = [var.kms_key_arn]
    }],
  )
}

# ---------------------------------------------------------------- roles

# Access role: lets App Runner pull the image from private ECR.
resource "aws_iam_role" "access" {
  name = substr("${var.name}-apprunner-access", 0, 64)
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "build.apprunner.amazonaws.com" } }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "access_ecr" {
  role       = aws_iam_role.access.name
  policy_arn = "arn:${local.partition}:iam::aws:policy/service-role/AWSAppRunnerServicePolicyForECRAccess"
}

# Instance role: the identity of the running container.
resource "aws_iam_role" "instance" {
  name = substr("${var.name}-apprunner-instance", 0, 64)
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "tasks.apprunner.amazonaws.com" } }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy" "instance_secrets" {
  count  = length(local.instance_policy_statements) > 0 ? 1 : 0
  name   = "read-runtime-secrets"
  role   = aws_iam_role.instance.id
  policy = jsonencode({ Version = "2012-10-17", Statement = local.instance_policy_statements })
}

resource "aws_iam_role_policy_attachment" "instance_extra" {
  for_each   = toset(var.additional_instance_policy_arns)
  role       = aws_iam_role.instance.name
  policy_arn = each.value
}

# ---------------------------------------------------------------- service

resource "aws_apprunner_auto_scaling_configuration_version" "this" {
  auto_scaling_configuration_name = substr(var.name, 0, 32)
  min_size                        = var.min_size
  max_size                        = var.max_size
  max_concurrency                 = var.max_concurrency
  tags                            = var.tags
}

resource "aws_apprunner_observability_configuration" "this" {
  count                            = var.observability_enabled ? 1 : 0
  observability_configuration_name = substr(var.name, 0, 32)
  trace_configuration {
    vendor = "AWSXRAY"
  }
  tags = var.tags
}

resource "aws_apprunner_service" "this" {
  service_name                   = var.name
  auto_scaling_configuration_arn = aws_apprunner_auto_scaling_configuration_version.this.arn

  source_configuration {
    auto_deployments_enabled = var.auto_deployments_enabled
    authentication_configuration {
      access_role_arn = aws_iam_role.access.arn
    }
    image_repository {
      image_identifier      = var.image_identifier
      image_repository_type = "ECR"
      image_configuration {
        port                          = tostring(var.port)
        start_command                 = var.start_command
        runtime_environment_variables = var.runtime_environment_variables
        runtime_environment_secrets   = var.runtime_environment_secrets
      }
    }
  }

  instance_configuration {
    cpu               = tostring(var.cpu)
    memory            = tostring(var.memory)
    instance_role_arn = aws_iam_role.instance.arn
  }

  health_check_configuration {
    protocol            = "HTTP"
    path                = var.health_check_path
    interval            = var.health_check_interval
    timeout             = var.health_check_timeout
    healthy_threshold   = var.healthy_threshold
    unhealthy_threshold = var.unhealthy_threshold
  }

  network_configuration {
    ingress_configuration {
      is_publicly_accessible = var.publicly_accessible
    }
    egress_configuration {
      egress_type       = var.vpc_connector_arn == null ? "DEFAULT" : "VPC"
      vpc_connector_arn = var.vpc_connector_arn
    }
  }

  dynamic "encryption_configuration" {
    for_each = var.kms_key_arn == null ? [] : [var.kms_key_arn]
    content {
      kms_key = encryption_configuration.value
    }
  }

  dynamic "observability_configuration" {
    for_each = var.observability_enabled ? [1] : []
    content {
      observability_enabled           = true
      observability_configuration_arn = aws_apprunner_observability_configuration.this[0].arn
    }
  }

  tags = var.tags

  # The image must be pullable and the secrets readable before the first deployment starts.
  depends_on = [aws_iam_role_policy_attachment.access_ecr, aws_iam_role_policy.instance_secrets]
}

# App Runner public endpoints cannot be IP-restricted natively; a regional WAF web ACL can.
resource "aws_wafv2_web_acl_association" "this" {
  count        = var.waf_web_acl_arn == null ? 0 : 1
  resource_arn = aws_apprunner_service.this.arn
  web_acl_arn  = var.waf_web_acl_arn
}
