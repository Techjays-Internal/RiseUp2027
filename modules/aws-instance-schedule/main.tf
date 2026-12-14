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
  name               = "${var.name}-scheduler"
  assume_role_policy = data.aws_iam_policy_document.assume.json
  tags               = var.tags
}

data "aws_iam_policy_document" "startstop" {
  statement {
    actions   = ["ec2:StartInstances", "ec2:StopInstances"]
    resources = [var.instance_arn]
  }
}

resource "aws_iam_role_policy" "scheduler" {
  name   = "start-stop-one-host"
  role   = aws_iam_role.scheduler.id
  policy = data.aws_iam_policy_document.startstop.json
}

resource "aws_scheduler_schedule" "this" {
  #checkov:skip=CKV_AWS_297:Accepted by the lead 2026-12-02 (policy/EXCEPTIONS.md): the payload is an instance ID.
  for_each = { start = var.start_cron, stop = var.stop_cron }

  name                         = "${var.name}-${each.key}"
  schedule_expression          = "cron(${each.value})"
  schedule_expression_timezone = var.timezone
  state                        = "ENABLED"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = "arn:aws:scheduler:::aws-sdk:ec2:${each.key}Instances"
    role_arn = aws_iam_role.scheduler.arn
    input    = jsonencode({ InstanceIds = [var.instance_id] })
  }
}
