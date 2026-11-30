# Office hours for a host, as today's dev server has (EventBridge Scheduler salesops-dev-start / salesops-dev-stop,
# 09:00 to 21:00 IST on weekdays). The role may start and stop this one instance, nothing else.

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["scheduler.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "scheduler" {
  name                 = "${var.name}-scheduler"
  assume_role_policy   = data.aws_iam_policy_document.assume.json
  permissions_boundary = var.permissions_boundary_arn

  tags = var.tags
}

data "aws_iam_policy_document" "start_stop" {
  statement {
    sid       = "StartAndStopThisHostOnly"
    actions   = ["ec2:StartInstances", "ec2:StopInstances"]
    resources = [var.instance_arn]
  }

  # With a customer-managed key, the schedule's execution role decrypts its own target input.
  dynamic "statement" {
    for_each = var.kms_key_arn == null ? [] : [var.kms_key_arn]
    content {
      sid       = "DecryptScheduleInput"
      actions   = ["kms:Decrypt"]
      resources = [statement.value]
    }
  }
}

resource "aws_iam_role_policy" "start_stop" {
  name   = "start-stop-host"
  role   = aws_iam_role.scheduler.id
  policy = data.aws_iam_policy_document.start_stop.json
}

resource "aws_scheduler_schedule" "start" {
  name                         = "${var.name}-start"
  description                  = "Start the BOS host for the working day"
  schedule_expression          = var.start_cron
  schedule_expression_timezone = var.timezone
  kms_key_arn                  = var.kms_key_arn

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = "arn:aws:scheduler:::aws-sdk:ec2:startInstances"
    role_arn = aws_iam_role.scheduler.arn
    input    = jsonencode({ InstanceIds = [var.instance_id] })
  }
}

resource "aws_scheduler_schedule" "stop" {
  name                         = "${var.name}-stop"
  description                  = "Stop the BOS host for the night"
  schedule_expression          = var.stop_cron
  schedule_expression_timezone = var.timezone
  kms_key_arn                  = var.kms_key_arn

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = "arn:aws:scheduler:::aws-sdk:ec2:stopInstances"
    role_arn = aws_iam_role.scheduler.arn
    input    = jsonencode({ InstanceIds = [var.instance_id] })
  }
}
