locals {
  base_tags = merge({ app = var.name }, var.tags)
  actions   = var.sns_topic_arn == null ? [] : [var.sns_topic_arn]
  # Full ARN or suffix -> the suffix CloudWatch uses as the dimension value.
  lbs = {
    for svc, lb in var.load_balancers : svc => {
      lb = regex("(app/[^/]+/[^/]+)$", lb.alb_arn)[0]
      tg = regex("(targetgroup/[^/]+/[^/]+)$", lb.target_group_arn)[0]
    }
  }

  # Single-metric alarms: "<service>-<check>" => definition.
  metric_alarms = merge(
    { for svc, lb in local.lbs : "${svc}-target-5xx" => {
      service   = svc, namespace = "AWS/ApplicationELB", metric = "HTTPCode_Target_5XX_Count"
      statistic = "Sum", extended = null, operator = "GreaterThanThreshold", threshold = var.target_5xx_threshold
      missing   = "notBreaching", dimensions = { LoadBalancer = lb.lb, TargetGroup = lb.tg }
      summary   = "more than ${var.target_5xx_threshold} HTTP 5XX responses from the ${svc} targets per ${var.period}s"
    } },
    { for svc, lb in local.lbs : "${svc}-response-time-p95" => {
      service   = svc, namespace = "AWS/ApplicationELB", metric = "TargetResponseTime"
      statistic = null, extended = "p95", operator = "GreaterThanThreshold", threshold = var.response_time_p95_threshold
      missing   = "notBreaching", dimensions = { LoadBalancer = lb.lb, TargetGroup = lb.tg }
      summary   = "p95 response time of ${svc} above ${var.response_time_p95_threshold}s"
    } },
    { for svc, lb in local.lbs : "${svc}-healthy-hosts" => {
      service   = svc, namespace = "AWS/ApplicationELB", metric = "HealthyHostCount"
      statistic = "Minimum", extended = null, operator = "LessThanThreshold", threshold = 1
      missing   = "breaching", dimensions = { LoadBalancer = lb.lb, TargetGroup = lb.tg }
      summary   = "no healthy ${svc} target behind the load balancer"
    } if var.healthy_hosts_alarm },
    { for svc in var.services : "${svc}-cpu" => {
      service   = svc, namespace = "AWS/ECS", metric = "CPUUtilization"
      statistic = "Average", extended = null, operator = "GreaterThanThreshold", threshold = var.cpu_threshold
      missing   = "missing", dimensions = { ClusterName = var.cluster_name, ServiceName = svc }
      summary   = "average CPU of ${svc} above ${coalesce(var.cpu_threshold, 0)}%"
    } if var.cpu_threshold != null },
    { for svc in var.services : "${svc}-memory" => {
      service   = svc, namespace = "AWS/ECS", metric = "MemoryUtilization"
      statistic = "Average", extended = null, operator = "GreaterThanThreshold", threshold = var.memory_threshold
      missing   = "missing", dimensions = { ClusterName = var.cluster_name, ServiceName = svc }
      summary   = "average memory of ${svc} above ${coalesce(var.memory_threshold, 0)}%"
    } if var.memory_threshold != null },
  )
}

# Load balancer and ECS utilisation alarms.
resource "aws_cloudwatch_metric_alarm" "metric" {
  for_each = local.metric_alarms

  alarm_name          = "${var.name}-${each.key}"
  alarm_description   = "infra-pilot ${var.name}: ${each.value.summary}. Triage: infra-pilot watch ${var.name} (or infra-pilot triage ${var.name})."
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  statistic           = each.value.statistic
  extended_statistic  = each.value.extended
  dimensions          = each.value.dimensions
  comparison_operator = each.value.operator
  threshold           = each.value.threshold
  period              = var.period
  evaluation_periods  = var.evaluation_periods
  datapoints_to_alarm = var.datapoints_to_alarm
  treat_missing_data  = each.value.missing
  alarm_actions       = local.actions
  ok_actions          = local.actions
  tags                = merge(local.base_tags, { service = each.value.service })

  lifecycle {
    precondition {
      condition     = each.value.namespace != "AWS/ECS" || var.cluster_name != null
      error_message = "cluster_name is required when services is not empty."
    }
  }
}

# Fewer running tasks than desired (Container Insights): DesiredTaskCount - RunningTaskCount > 0.
resource "aws_cloudwatch_metric_alarm" "running_tasks" {
  for_each = var.running_tasks_alarm ? toset(var.services) : toset([])

  alarm_name          = "${var.name}-${each.key}-running-tasks"
  alarm_description   = "infra-pilot ${var.name}: ${each.key} runs fewer tasks than desired. Triage: infra-pilot watch ${var.name} (or infra-pilot triage ${var.name})."
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  evaluation_periods  = var.evaluation_periods
  datapoints_to_alarm = var.datapoints_to_alarm
  treat_missing_data  = "missing"
  alarm_actions       = local.actions
  ok_actions          = local.actions
  tags                = merge(local.base_tags, { service = each.key })

  metric_query {
    id          = "missing_tasks"
    expression  = "desired - running"
    label       = "Desired minus running tasks"
    return_data = true
  }
  metric_query {
    id = "desired"
    metric {
      namespace   = "ECS/ContainerInsights"
      metric_name = "DesiredTaskCount"
      period      = var.period
      stat        = "Average"
      dimensions  = { ClusterName = var.cluster_name, ServiceName = each.key }
    }
  }
  metric_query {
    id = "running"
    metric {
      namespace   = "ECS/ContainerInsights"
      metric_name = "RunningTaskCount"
      period      = var.period
      stat        = "Average"
      dimensions  = { ClusterName = var.cluster_name, ServiceName = each.key }
    }
  }

  lifecycle {
    precondition {
      condition     = var.cluster_name != null
      error_message = "cluster_name is required when services is not empty."
    }
  }
}

# No (or too few) running tasks at all: catches a service scaled to zero (2026-12-06 drill: the model
# was scaled to 0, desired == running == 0, and the gateway answered 429/timeouts, not 5XX).
# Missing data counts as breaching: with zero tasks Container Insights stops reporting the metric.
resource "aws_cloudwatch_metric_alarm" "min_running_tasks" {
  for_each = var.min_running_tasks > 0 ? toset(var.services) : toset([])

  alarm_name          = "${var.name}-${each.key}-no-running-tasks"
  alarm_description   = "infra-pilot ${var.name}: ${each.key} runs fewer than ${var.min_running_tasks} task(s). Triage: infra-pilot watch ${var.name} (or infra-pilot triage ${var.name})."
  namespace           = "ECS/ContainerInsights"
  metric_name         = "RunningTaskCount"
  dimensions          = { ClusterName = var.cluster_name, ServiceName = each.key }
  statistic           = "Maximum"
  period              = var.period
  comparison_operator = "LessThanThreshold"
  threshold           = var.min_running_tasks
  evaluation_periods  = var.evaluation_periods
  datapoints_to_alarm = var.datapoints_to_alarm
  treat_missing_data  = "breaching" # Container Insights stops reporting RunningTaskCount when a service has no tasks
  alarm_actions       = local.actions
  ok_actions          = local.actions
  tags                = merge(local.base_tags, { service = each.key })

  lifecycle {
    precondition {
      condition     = var.cluster_name != null
      error_message = "cluster_name is required when services is not empty."
    }
  }
}
