locals {
  # Named port: ECS Service Connect refers to it.
  port_mappings = var.port == null ? [] : [{ name = "main", containerPort = var.port, protocol = "tcp" }]
  environment   = [for k in sort(keys(var.environment)) : { name = k, value = var.environment[k] }]
  secrets       = [for k in sort(keys(var.secrets)) : { name = k, valueFrom = var.secrets[k] }]
  secret_arns   = distinct([for v in values(var.secrets) : v])

  # config_files: container path => content. ECS has no file mounts, so an init container writes the
  # files into task volumes (one per directory, which replaces that directory) before the app starts.
  file_dirs   = distinct([for p in keys(var.config_files) : dirname(p)])
  dir_volumes = { for d in local.file_dirs : d => "files-${substr(sha1(d), 0, 8)}" }
  init_script = join(" && ", concat(
    [for d in local.file_dirs : "mkdir -p /mnt/${local.dir_volumes[d]}"],
    [for p, c in var.config_files : "printf '%s' \"$F_${substr(sha1(p), 0, 8)}\" | base64 -d > /mnt/${local.dir_volumes[dirname(p)]}/${basename(p)}"],
  ))
  # writable_paths: empty task-local volumes, writable even with a read-only root filesystem.
  rw_volumes = { for p in var.writable_paths : p => "rw-${substr(sha1(p), 0, 8)}" }

  init_container = {
    name                   = "config-files"
    image                  = var.init_image
    essential              = false
    readonlyRootFilesystem = true # writes only into the task volumes
    command                = ["sh", "-c", local.init_script]
    environment            = [for p, c in var.config_files : { name = "F_${substr(sha1(p), 0, 8)}", value = base64encode(c) }]
    mountPoints            = [for d, v in local.dir_volumes : { sourceVolume = v, containerPath = "/mnt/${v}" }]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.this.name
        awslogs-region        = data.aws_region.current.region
        awslogs-stream-prefix = "${var.name}-init"
      }
    }
  }
  has_files = length(var.config_files) > 0
  # IAM role names are limited to 64 characters: long names are shortened with a stable hash suffix.
  role_base   = "${var.cluster_name}-${var.name}"
  role_prefix = length(local.role_base) <= 54 ? local.role_base : "${substr(local.role_base, 0, 45)}-${substr(md5(local.role_base), 0, 8)}"
}

data "aws_region" "current" {}

resource "aws_cloudwatch_log_group" "this" {
  name              = "/ecs/${var.cluster_name}/${var.name}"
  retention_in_days = var.log_retention_days
  kms_key_id        = var.kms_key_arn
  tags              = var.tags
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

# Execution role: pull images, write logs, read only the secrets this service is given.
resource "aws_iam_role" "execution" {
  name               = "${local.role_prefix}-exec"
  assume_role_policy = data.aws_iam_policy_document.assume.json
  tags               = var.tags
}

resource "aws_iam_role_policy" "execution" {
  name = "pull-log-secrets"
  role = aws_iam_role.execution.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat([
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*" # GetAuthorizationToken does not support resource-level permissions
      },
      {
        Effect   = "Allow"
        Action   = ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"]
        Resource = "arn:aws:ecr:*:*:repository/*"
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.this.arn}:*"
      }
      ], length(local.secret_arns) == 0 ? [] : [{
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = local.secret_arns
        }], length(local.secret_arns) == 0 || var.kms_key_arn == null ? [] : [{
        # Secrets encrypted with the customer-managed key: decrypt only through Secrets Manager.
        Effect    = "Allow"
        Action    = ["kms:Decrypt"]
        Resource  = var.kms_key_arn
        Condition = { StringEquals = { "kms:ViaService" = "secretsmanager.${data.aws_region.current.region}.amazonaws.com" } }
    }])
  })
}

# Task role: the application's own AWS permissions (none by default).
resource "aws_iam_role" "task" {
  name               = "${local.role_prefix}-task"
  assume_role_policy = data.aws_iam_policy_document.assume.json
  tags               = var.tags
}

# Least-privilege permissions for the application itself, e.g. bedrock:InvokeModel on named models.
resource "aws_iam_role_policy" "task" {
  count = length(var.task_policy_statements) > 0 ? 1 : 0
  name  = "app-permissions"
  role  = aws_iam_role.task.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = var.task_policy_statements
  })
}

resource "aws_ecs_task_definition" "this" {
  family                   = "${var.cluster_name}-${var.name}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = tostring(var.cpu)
  memory                   = tostring(var.memory)
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = var.cpu_architecture
  }

  dynamic "volume" {
    for_each = merge(local.dir_volumes, local.rw_volumes)
    content {
      name = volume.value
    }
  }

  container_definitions = jsonencode(concat(local.has_files ? [local.init_container] : [], [{
    name                   = var.name
    image                  = var.image
    essential              = true
    privileged             = false
    readonlyRootFilesystem = var.read_only_root_filesystem
    command                = length(var.command) > 0 ? var.command : null
    portMappings           = local.port_mappings
    environment            = local.environment
    secrets                = local.secrets
    mountPoints = concat(
      [for d, v in local.dir_volumes : { sourceVolume = v, containerPath = d, readOnly = true }],
      [for d, v in local.rw_volumes : { sourceVolume = v, containerPath = d, readOnly = false }],
    )
    dependsOn = local.has_files ? [{ containerName = "config-files", condition = "SUCCESS" }] : []
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.this.name
        awslogs-region        = data.aws_region.current.region
        awslogs-stream-prefix = var.name
      }
    }
  }]))
  tags = var.tags

  lifecycle {
    precondition {
      condition     = length(setintersection(keys(local.rw_volumes), local.file_dirs)) == 0
      error_message = "writable_paths must not repeat a config_files directory (those volumes are read-only)."
    }
  }
}

resource "aws_service_discovery_service" "this" {
  count = var.enable_service_discovery ? 1 : 0
  name  = var.name
  dns_config {
    namespace_id   = var.namespace_id
    routing_policy = "MULTIVALUE"
    dns_records {
      type = "A"
      ttl  = 10
    }
  }
  tags = var.tags
}

resource "aws_ecs_service" "this" {
  name                               = var.name
  cluster                            = var.cluster_arn
  task_definition                    = aws_ecs_task_definition.this.arn
  desired_count                      = var.desired_count
  launch_type                        = "FARGATE"
  enable_execute_command             = false
  propagate_tags                     = "SERVICE"
  deployment_minimum_healthy_percent = var.deployment_minimum_healthy_percent
  deployment_maximum_percent         = var.deployment_maximum_percent

  health_check_grace_period_seconds = var.target_group_arn == null ? null : var.health_check_grace_period_seconds

  # Off by default (variables_scale.tf): stops a failing deployment and rolls back.
  dynamic "deployment_circuit_breaker" {
    for_each = var.deployment_circuit_breaker ? [1] : []
    content {
      enable   = true
      rollback = true
    }
  }

  dynamic "load_balancer" {
    for_each = var.target_group_arn == null ? [] : [1]
    content {
      target_group_arn = var.target_group_arn
      container_name   = var.name
      container_port   = var.port
    }
  }

  network_configuration {
    subnets          = var.subnet_ids
    security_groups  = concat(var.security_group_ids, aws_security_group.this[*].id)
    assign_public_ip = false
  }

  # Service Connect: other services reach this one by its bare name (for example redis:6379 or
  # db:5432), as in docker compose, so apps with hard-coded compose hostnames work unchanged.
  dynamic "service_connect_configuration" {
    for_each = var.service_connect_namespace == null ? [] : [1]
    content {
      enabled   = true
      namespace = var.service_connect_namespace
      dynamic "service" {
        for_each = var.port == null ? [] : [1]
        content {
          port_name      = "main"
          discovery_name = "${var.name}-sc"
          client_alias {
            port     = var.port
            dns_name = var.name
          }
        }
      }
    }
  }

  dynamic "service_registries" {
    for_each = aws_service_discovery_service.this
    content {
      registry_arn = service_registries.value.arn
    }
  }
  tags = var.tags

  lifecycle {
    precondition {
      condition     = length(var.security_group_ids) > 0 || var.create_security_group
      error_message = "give security_group_ids or set create_security_group = true."
    }
  }
}
