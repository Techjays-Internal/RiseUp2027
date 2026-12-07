output "arns" {
  description = "Secret key => ARN, for ecs-service var.secrets."
  value       = { for k, s in aws_secretsmanager_secret.this : k => s.arn }
}
output "generated_values" {
  description = "Generated secret values, for composing connection strings."
  value       = { for k, v in random_password.generated : k => v.result }
  sensitive   = true
}
