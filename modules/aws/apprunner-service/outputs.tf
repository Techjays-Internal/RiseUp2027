output "service_arn" {
  description = "Service ARN."
  value       = aws_apprunner_service.this.arn
}

output "service_id" {
  description = "Service ID."
  value       = aws_apprunner_service.this.service_id
}

output "service_url" {
  description = "Public HTTPS URL of the service (health check: GET service_url + health_check_path)."
  value       = "https://${aws_apprunner_service.this.service_url}"
}

output "status" {
  description = "Service status (RUNNING when healthy)."
  value       = aws_apprunner_service.this.status
}

output "access_role_arn" {
  description = "ECR access role ARN."
  value       = aws_iam_role.access.arn
}

output "instance_role_name" {
  description = "Instance role name, to attach further least-privilege policies."
  value       = aws_iam_role.instance.name
}
