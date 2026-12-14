# SageMaker real-time inference endpoint: model, endpoint configuration (encrypted ML volume) and
# endpoint, with an execution role limited to this model's image, artefact, logs and key.
data "aws_region" "current" {}
data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  partition = data.aws_partition.current.partition
  region    = data.aws_region.current.region
  account   = data.aws_caller_identity.current.account_id

  # An ECR image (<account>.dkr.ecr.<region>.amazonaws.com/<repo>[:tag|@digest]) is pulled with a
  # role scoped to its repository; other registries need no ECR permissions.
  ecr                = regex("^(?:(\\d{12})\\.dkr\\.ecr\\.([a-z0-9-]+)\\.amazonaws\\.com/([^:@]+))?", var.model_image)
  ecr_repository_arn = local.ecr[0] == null ? null : "arn:${local.partition}:ecr:${local.ecr[1]}:${local.ecr[0]}:repository/${local.ecr[2]}"

  model_object_arn = var.model_data_url == null ? null : "arn:${local.partition}:s3:::${trimprefix(var.model_data_url, "s3://")}"
  in_vpc           = length(var.subnet_ids) > 0
  log_group_arn    = "arn:${local.partition}:logs:${local.region}:${local.account}:log-group:/aws/sagemaker/Endpoints/${var.name}"
  role_name        = "${var.name}-sagemaker"
}

# SageMaker writes container logs to /aws/sagemaker/Endpoints/<endpoint>; created here so it is
# encrypted and has a retention period.
resource "aws_cloudwatch_log_group" "this" {
  name              = "/aws/sagemaker/Endpoints/${var.name}"
  retention_in_days = var.log_retention_days
  kms_key_id        = var.kms_key_arn
  tags              = var.tags
}

resource "aws_iam_role" "this" {
  name = local.role_name
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "sagemaker.amazonaws.com" }
      # Confused-deputy protection: only SageMaker acting for this account may assume the role.
      Condition = { StringEquals = { "aws:SourceAccount" = local.account } }
    }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy" "this" {
  name = "model-hosting"
  role = aws_iam_role.this.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [
        {
          Effect   = "Allow"
          Action   = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"]
          Resource = "${local.log_group_arn}:*"
        },
        {
          Effect    = "Allow"
          Action    = ["cloudwatch:PutMetricData"]
          Resource  = "*" # PutMetricData has no resource-level permissions; limited to SageMaker namespaces
          Condition = { StringLike = { "cloudwatch:namespace" = ["/aws/sagemaker/*", "AWS/SageMaker"] } }
        },
      ],
      local.ecr_repository_arn == null ? [] : [
        {
          Effect   = "Allow"
          Action   = ["ecr:GetAuthorizationToken"]
          Resource = "*" # GetAuthorizationToken does not support resource-level permissions
        },
        {
          Effect   = "Allow"
          Action   = ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"]
          Resource = local.ecr_repository_arn
        },
      ],
      local.model_object_arn == null ? [] : [{
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = local.model_object_arn
      }],
      var.kms_key_arn == null ? [] : [{
        Effect   = "Allow"
        Action   = ["kms:Decrypt", "kms:GenerateDataKey", "kms:DescribeKey"]
        Resource = var.kms_key_arn
      }],
      !local.in_vpc ? [] : [{
        # Network interfaces in the caller's subnets; these EC2 actions have no resource-level scoping.
        Effect = "Allow"
        Action = [
          "ec2:CreateNetworkInterface", "ec2:CreateNetworkInterfacePermission", "ec2:DeleteNetworkInterface",
          "ec2:DeleteNetworkInterfacePermission", "ec2:DescribeNetworkInterfaces", "ec2:DescribeVpcs",
          "ec2:DescribeDhcpOptions", "ec2:DescribeSubnets", "ec2:DescribeSecurityGroups",
        ]
        Resource = "*"
      }],
    )
  })
}

# Models and endpoint configurations are immutable: a change creates a new one and the endpoint
# switches to it in place (blue/green inside SageMaker), then the old one is deleted.
resource "aws_sagemaker_model" "this" {
  execution_role_arn       = aws_iam_role.this.arn
  enable_network_isolation = var.enable_network_isolation

  primary_container {
    image          = var.model_image
    model_data_url = var.model_data_url
    environment    = var.environment
    mode           = "SingleModel"
  }

  dynamic "vpc_config" {
    for_each = local.in_vpc ? [1] : []
    content {
      subnets            = var.subnet_ids
      security_group_ids = var.security_group_ids
    }
  }

  tags = merge(var.tags, { Name = var.name })

  lifecycle {
    create_before_destroy = true
    precondition {
      condition     = !local.in_vpc || length(var.security_group_ids) > 0
      error_message = "security_group_ids are required when subnet_ids is set."
    }
  }
  # The role's permissions must exist before SageMaker validates the image and artefact.
  depends_on = [aws_iam_role_policy.this]
}

resource "aws_sagemaker_endpoint_configuration" "this" {
  name_prefix = "${var.name}-"
  kms_key_arn = var.kms_key_arn

  production_variants {
    variant_name                                      = "AllTraffic"
    model_name                                        = aws_sagemaker_model.this.name
    instance_type                                     = var.instance_type
    initial_instance_count                            = var.initial_instance_count
    initial_variant_weight                            = 1
    container_startup_health_check_timeout_in_seconds = var.container_startup_health_check_timeout_in_seconds
  }

  tags = var.tags

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_sagemaker_endpoint" "this" {
  name                 = var.name
  endpoint_config_name = aws_sagemaker_endpoint_configuration.this.name
  tags                 = var.tags
  depends_on           = [aws_cloudwatch_log_group.this]
}
