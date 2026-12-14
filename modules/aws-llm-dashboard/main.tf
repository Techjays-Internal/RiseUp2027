# Cost and latency dashboard for the model gateway, fed by the metrics it publishes to
# CloudWatch once a minute (llmops/gateway/gateway.py, CloudWatchPublisher -> var.namespace).
# Three alarms: p95 latency, hosted-model spend per hour, error rate.

locals {
  per_model = { for m in var.models : m => ["Environment", var.environment, "Model", m] }

  latency = { for stat in ["p50", "p95"] : stat => [
    for m, d in local.per_model : concat([var.namespace, "Latency"], d, [{ stat = stat, label = "${m} ${stat}" }])
  ] }

  widgets = concat([
    { type = "text", x = 0, y = 0, width = 24, height = 2, properties = { markdown = join("", [
      "## ${var.name}: model gateway\n",
      "Per-request metrics from the gateway (latency, tokens, errors, hosted spend at routes.yaml prices). ",
      "Self-hosted cost is the instance hour, not shown per request: see llmops/bench."
    ]) } },
    { type = "metric", x = 0, y = 2, width = 12, height = 6, properties = {
    title = "Latency p50 (ms)", region = var.region, view = "timeSeries", period = 60, metrics = local.latency["p50"] } },
    { type = "metric", x = 12, y = 2, width = 12, height = 6, properties = {
      title = "Latency p95 (ms)", region = var.region, view = "timeSeries", period = 60, metrics = local.latency["p95"],
    annotations = { horizontal = [{ label = "alarm", value = var.p95_latency_ms }] } } },
    { type = "metric", x = 0, y = 8, width = 8, height = 6, properties = {
      title = "Requests per minute", region = var.region, view = "timeSeries", stat = "Sum", period = 60,
    metrics = [for m, d in local.per_model : concat([var.namespace, "Requests"], d, [{ label = m }])] } },
    { type = "metric", x = 8, y = 8, width = 8, height = 6, properties = {
      title = "Errors (5xx) per minute", region = var.region, view = "timeSeries", stat = "Sum", period = 60,
    metrics = [for m, d in local.per_model : concat([var.namespace, "Errors"], d, [{ label = m }])] } },
    { type = "metric", x = 16, y = 8, width = 8, height = 6, properties = {
      title = "Tokens per minute (prompt + completion)", region = var.region, view = "timeSeries", stat = "Sum", period = 60,
      metrics = concat(
        [for m, d in local.per_model : concat([var.namespace, "PromptTokens"], d, [{ label = "${m} in" }])],
        [for m, d in local.per_model : concat([var.namespace, "CompletionTokens"], d, [{ label = "${m} out" }])],
    ) } },
    { type = "metric", x = 0, y = 14, width = 12, height = 6, properties = {
      title   = "Hosted spend (USD per hour)", region = var.region, view = "timeSeries", stat = "Sum", period = 3600,
      metrics = [for m, d in local.per_model : concat([var.namespace, "CostUSD"], d, [{ label = m }])],
    annotations = { horizontal = [{ label = "alarm", value = var.hourly_spend_usd }] } } },
    ], var.instance_id == "" ? [] : [
    { type = "metric", x = 12, y = 14, width = 12, height = 6, properties = {
      title = "Serving host CPU %", region = var.region, view = "timeSeries", stat = "Average", period = 60,
    metrics = [["AWS/EC2", "CPUUtilization", "InstanceId", var.instance_id]] } },
  ])
}

resource "aws_cloudwatch_dashboard" "this" {
  dashboard_name = var.name
  dashboard_body = jsonencode({ widgets = local.widgets })
}

resource "aws_cloudwatch_metric_alarm" "p95_latency" {
  alarm_name          = "${var.name}-p95-latency"
  alarm_description   = "Gateway p95 latency above ${var.p95_latency_ms} ms for 3 of 5 minutes. See llmops/README.md, When an alarm fires."
  namespace           = var.namespace
  metric_name         = "Latency"
  dimensions          = { Environment = var.environment }
  extended_statistic  = "p95"
  period              = 60
  evaluation_periods  = 5
  datapoints_to_alarm = 3
  threshold           = var.p95_latency_ms
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [var.alarm_topic_arn]
  ok_actions          = [var.alarm_topic_arn]
  tags                = var.tags
}

resource "aws_cloudwatch_metric_alarm" "hourly_spend" {
  alarm_name          = "${var.name}-hourly-spend"
  alarm_description   = "Hosted-model spend through the gateway above ${var.hourly_spend_usd} USD in one hour."
  namespace           = var.namespace
  metric_name         = "CostUSD"
  dimensions          = { Environment = var.environment }
  statistic           = "Sum"
  period              = 3600
  evaluation_periods  = 1
  threshold           = var.hourly_spend_usd
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [var.alarm_topic_arn]
  tags                = var.tags
}

resource "aws_cloudwatch_metric_alarm" "error_rate" {
  alarm_name          = "${var.name}-error-rate"
  alarm_description   = "More than ${var.error_rate_percent} percent of gateway requests failed for 3 of 5 minutes."
  evaluation_periods  = 5
  datapoints_to_alarm = 3
  threshold           = var.error_rate_percent
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [var.alarm_topic_arn]
  ok_actions          = [var.alarm_topic_arn]
  tags                = var.tags

  metric_query {
    id          = "rate"
    expression  = "IF(requests > 0, 100 * errors / requests, 0)"
    label       = "error percent"
    return_data = true
  }
  metric_query {
    id = "errors"
    metric {
      namespace   = var.namespace
      metric_name = "Errors"
      dimensions  = { Environment = var.environment }
      stat        = "Sum"
      period      = 60
    }
  }
  metric_query {
    id = "requests"
    metric {
      namespace   = var.namespace
      metric_name = "Requests"
      dimensions  = { Environment = var.environment }
      stat        = "Sum"
      period      = 60
    }
  }
}
