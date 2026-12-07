output "instance_id" {
  description = "Instance ID (health check: instance state running)."
  value       = aws_instance.this.id
}

output "private_ip" {
  description = "Private IP address."
  value       = aws_instance.this.private_ip
}

output "security_group_id" {
  description = "Instance security group."
  value       = aws_security_group.this.id
}

output "role_name" {
  description = "Instance role name, to attach further least-privilege policies."
  value       = aws_iam_role.this.name
}
