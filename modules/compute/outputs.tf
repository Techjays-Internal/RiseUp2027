output "instance_id" {
  description = "ID of the host instance."
  value       = aws_instance.host.id
}

output "instance_arn" {
  description = "ARN of the host instance (for scoping the scheduler and the deploy role to this host only)."
  value       = aws_instance.host.arn
}

output "public_ip" {
  description = "The host's Elastic IP."
  value       = aws_eip.this.public_ip
}

output "hostname" {
  description = "SERVER_HOSTNAME: the Elastic IP with dashes, at sslip.io."
  value       = local.hostname
}

output "mission_control_url" {
  description = "Where Mission Control will answer once BOS is deployed."
  value       = "https://${local.hostname}/mc/"
}

output "role_name" {
  description = "Name of the host's IAM role."
  value       = aws_iam_role.host.name
}


output "ssm_session_command" {
  description = "How to get a shell on the host (Session Manager, no SSH)."
  value       = "aws ssm start-session --target ${aws_instance.host.id}"
}

output "data_mount" {
  description = "Where the data volume is mounted, or null when there is none."
  value       = var.attach_data_volume ? "/var/lib/docker" : null
}
