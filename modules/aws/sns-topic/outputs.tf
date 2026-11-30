output "topic_arn" {
  description = "Topic ARN."
  value       = aws_sns_topic.this.arn
}

output "subscription_arns" {
  description = "Subscription ARNs: label => ARN."
  value       = merge({ for k, s in aws_sns_topic_subscription.sqs : k => s.arn }, { for k, s in aws_sns_topic_subscription.lambda : k => s.arn })
}
