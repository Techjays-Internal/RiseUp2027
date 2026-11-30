output "topic_arn" {
  description = "SNS topic for alerts; other alarms (the budget) can publish here."
  value       = aws_sns_topic.alerts.arn
}
