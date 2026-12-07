output "instance_id" {
  description = "GPU host, for SSM send-command and port forwarding."
  value       = aws_instance.host.id
}

output "instance_type" {
  value = aws_instance.host.instance_type
}

output "ami_id" {
  description = "Deep Learning Base AMI resolved at create time (recorded for reproducibility)."
  value       = aws_instance.host.ami
  sensitive   = true
}

output "ssm_prefix" {
  description = "Parameter Store prefix the host may read (GEMINI_API_KEY, HF_TOKEN)."
  value       = "/${var.name}"
}

output "alerts_topic_arn" {
  value = aws_sns_topic.alerts.arn
}
