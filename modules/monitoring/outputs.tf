output "alerts_topic_arn" {
  description = "SNS topic for alarms and budget notices."
  value       = aws_sns_topic.alerts.arn
}

output "alarm_names" {
  description = "CloudWatch alarms on the host."
  value = concat(
    [aws_cloudwatch_metric_alarm.instance_check.alarm_name, aws_cloudwatch_metric_alarm.system_check.alarm_name],
    [for a in aws_cloudwatch_metric_alarm.cpu_credits : a.alarm_name],
  )
}

output "budget_name" {
  description = "Monthly budget, or null when off."
  value       = try(aws_budgets_budget.monthly[0].name, null)
}
