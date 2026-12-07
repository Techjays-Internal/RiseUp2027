# Optional weekday stop/start for dev hosts (EventBridge Scheduler universal EC2 targets).

resource "aws_iam_role" "scheduler" {
  count = var.schedule_enabled ? 1 : 0
  name  = substr("${var.name}-compose-scheduler", 0, 64)
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "scheduler.amazonaws.com" }
      Condition = { StringEquals = { "aws:SourceAccount" = local.account } }
    }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy" "scheduler" {
  count = var.schedule_enabled ? 1 : 0
  name  = "start-stop-instance"
  role  = aws_iam_role.scheduler[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [{
        Effect   = "Allow"
        Action   = ["ec2:StartInstances", "ec2:StopInstances"]
        Resource = [aws_instance.this.arn]
      }],
      # Starting an instance whose volume uses a customer-managed key needs a grant for EC2.
      var.kms_key_arn == null ? [] : [{
        Effect    = "Allow"
        Action    = ["kms:CreateGrant"]
        Resource  = [var.kms_key_arn]
        Condition = { Bool = { "kms:GrantIsForAWSResource" = "true" } }
      }],
    )
  })
}

resource "aws_scheduler_schedule" "start" {
  count                        = var.schedule_enabled ? 1 : 0
  name                         = substr("${var.name}-start", 0, 64)
  description                  = "Start compose host ${var.name}"
  schedule_expression          = var.schedule_start_expression
  schedule_expression_timezone = var.schedule_timezone
  flexible_time_window {
    mode = "OFF"
  }
  target {
    arn      = "arn:${local.partition}:scheduler:::aws-sdk:ec2:startInstances"
    role_arn = aws_iam_role.scheduler[0].arn
    input    = jsonencode({ InstanceIds = [aws_instance.this.id] })
  }
}

resource "aws_scheduler_schedule" "stop" {
  count                        = var.schedule_enabled ? 1 : 0
  name                         = substr("${var.name}-stop", 0, 64)
  description                  = "Stop compose host ${var.name}"
  schedule_expression          = var.schedule_stop_expression
  schedule_expression_timezone = var.schedule_timezone
  flexible_time_window {
    mode = "OFF"
  }
  target {
    arn      = "arn:${local.partition}:scheduler:::aws-sdk:ec2:stopInstances"
    role_arn = aws_iam_role.scheduler[0].arn
    input    = jsonencode({ InstanceIds = [aws_instance.this.id] })
  }
}
