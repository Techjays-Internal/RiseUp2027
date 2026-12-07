locals {
  public_ip = var.eip_enabled ? aws_eip.this[0].public_ip : aws_instance.this.public_ip
}

output "instance_id" {
  description = "Instance ID (SSM Session Manager target; health check: instance state running)."
  value       = aws_instance.this.id
}

output "public_ip" {
  description = "Elastic IP when eip_enabled, else the instance public IP (empty in a private subnet)."
  value       = local.public_ip
}

output "private_ip" {
  description = "Private IP address."
  value       = aws_instance.this.private_ip
}

output "security_group_id" {
  description = "Host security group."
  value       = aws_security_group.this.id
}

output "role_name" {
  description = "Instance role name, to attach further least-privilege policies."
  value       = aws_iam_role.this.name
}

output "url" {
  description = "Health URL: http://<public or private IP><health_path>."
  value       = "http://${coalesce(local.public_ip, aws_instance.this.private_ip)}${var.health_path}"
}

output "log_group_name" {
  description = "CloudWatch log group of the bootstrap log (null when cloudwatch_logs_enabled is false)."
  value       = var.cloudwatch_logs_enabled ? aws_cloudwatch_log_group.bootstrap[0].name : null
}
