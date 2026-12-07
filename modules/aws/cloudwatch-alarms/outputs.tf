output "alarm_names" {
  description = "Alarm names: \"<service>-<check>\" => alarm name (checks: target-5xx, response-time-p95, healthy-hosts, cpu, memory, running-tasks, no-running-tasks)."
  value = merge(
    { for k, a in aws_cloudwatch_metric_alarm.metric : k => a.alarm_name },
    { for k, a in aws_cloudwatch_metric_alarm.running_tasks : "${k}-running-tasks" => a.alarm_name },
    { for k, a in aws_cloudwatch_metric_alarm.min_running_tasks : "${k}-no-running-tasks" => a.alarm_name },
  )
}

output "alarm_arns" {
  description = "Alarm ARNs: \"<service>-<check>\" => ARN (for composite alarms or dashboards)."
  value = merge(
    { for k, a in aws_cloudwatch_metric_alarm.metric : k => a.arn },
    { for k, a in aws_cloudwatch_metric_alarm.running_tasks : "${k}-running-tasks" => a.arn },
    { for k, a in aws_cloudwatch_metric_alarm.min_running_tasks : "${k}-no-running-tasks" => a.arn },
  )
}

output "alarm_name_prefix" {
  description = "Prefix of every alarm name (\"<name>-\"); infra-pilot watch lists the alarms with it."
  value       = "${var.name}-"
}
