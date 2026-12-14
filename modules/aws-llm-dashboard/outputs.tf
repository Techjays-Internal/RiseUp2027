output "dashboard_name" {
  description = "CloudWatch dashboard name."
  value       = aws_cloudwatch_dashboard.this.dashboard_name
}

output "dashboard_url" {
  description = "Console link to the dashboard."
  value       = "https://${var.region}.console.aws.amazon.com/cloudwatch/home?region=${var.region}#dashboards/dashboard/${aws_cloudwatch_dashboard.this.dashboard_name}"
}

output "alarm_names" {
  description = "The three alarms: p95 latency, hourly hosted spend, error rate."
  value       = [aws_cloudwatch_metric_alarm.p95_latency.alarm_name, aws_cloudwatch_metric_alarm.hourly_spend.alarm_name, aws_cloudwatch_metric_alarm.error_rate.alarm_name]
}
