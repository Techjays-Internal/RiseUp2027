# What watches the host from outside it. Today: the CloudWatch alarm salesops-v15-host-status-check emails through the
# SNS topic salesops-v15-alerts, "since the timer cannot report a host that is down" (docs/AWS-ACCESS.md), and a
# monthly budget emails the owner. Everything inside the host (mail not read, Brain events stuck, disk, certificate)
# stays with deploy/aws/salesops-v15-alerts.py, which the deploy installs.

data "aws_partition" "current" {}
data "aws_region" "current" {}

resource "aws_sns_topic" "alerts" {
  name              = "${var.name}-alerts"
  kms_master_key_id = var.kms_key_arn

  tags = var.tags
}

resource "aws_sns_topic_subscription" "email" {
  for_each = toset(var.alarm_emails)

  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = each.value
}

resource "aws_cloudwatch_metric_alarm" "instance_check" {
  alarm_name          = "${var.name}-host-status-check"
  alarm_description   = "The BOS host failed its instance status check: the OS or the stack is not answering."
  namespace           = "AWS/EC2"
  metric_name         = "StatusCheckFailed_Instance"
  dimensions          = { InstanceId = var.instance_id }
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 3
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]

  tags = var.tags
}

resource "aws_cloudwatch_metric_alarm" "system_check" {
  alarm_name          = "${var.name}-host-system-check"
  alarm_description   = "AWS hardware or network under the BOS host failed.${var.auto_recover ? " The instance is recovered automatically." : ""}"
  namespace           = "AWS/EC2"
  metric_name         = "StatusCheckFailed_System"
  dimensions          = { InstanceId = var.instance_id }
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  alarm_actions = concat(
    [aws_sns_topic.alerts.arn],
    var.auto_recover ? ["arn:${data.aws_partition.current.partition}:automate:${data.aws_region.current.region}:ec2:recover"] : [],
  )
  ok_actions = [aws_sns_topic.alerts.arn]

  tags = var.tags
}

# A t4g host that spends its credits slows to its baseline; the Brain's 1-4 minute emails get slower still.
resource "aws_cloudwatch_metric_alarm" "cpu_credits" {
  count = var.cpu_credit_alarm ? 1 : 0

  alarm_name          = "${var.name}-host-cpu-credits-low"
  alarm_description   = "The BOS host is running out of CPU credits and will be throttled to its baseline."
  namespace           = "AWS/EC2"
  metric_name         = "CPUCreditBalance"
  dimensions          = { InstanceId = var.instance_id }
  statistic           = "Minimum"
  period              = 300
  evaluation_periods  = 3
  threshold           = 20
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]

  tags = var.tags
}

resource "aws_budgets_budget" "monthly" {
  count = var.monthly_budget_usd > 0 ? 1 : 0

  name         = "${var.name}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "cost_filter" {
    for_each = var.budget_filter_by_tag ? [1] : []
    content {
      name   = "TagKeyValue"
      values = ["user:Environment$${var.environment}"]
    }
  }

  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 80
    threshold_type            = "PERCENTAGE"
    notification_type         = "ACTUAL"
    subscriber_sns_topic_arns = [aws_sns_topic.alerts.arn]
  }

  notification {
    comparison_operator       = "GREATER_THAN"
    threshold                 = 100
    threshold_type            = "PERCENTAGE"
    notification_type         = "FORECASTED"
    subscriber_sns_topic_arns = [aws_sns_topic.alerts.arn]
  }

  tags = var.tags
}

# Budgets may publish to the topic.
data "aws_iam_policy_document" "topic" {
  statement {
    sid       = "CloudWatchAndBudgetsPublish"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]
    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com", "budgets.amazonaws.com"]
    }
  }
}

resource "aws_sns_topic_policy" "alerts" {
  arn    = aws_sns_topic.alerts.arn
  policy = data.aws_iam_policy_document.topic.json
}
