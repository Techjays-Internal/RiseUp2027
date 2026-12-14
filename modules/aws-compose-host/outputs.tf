output "instance_id" {
  description = "EC2 instance ID (for SSM sessions, schedules, alarms and the deploy role)."
  value       = aws_instance.this.id
}

output "instance_arn" {
  description = "EC2 instance ARN."
  value       = aws_instance.this.arn
}

output "public_ip" {
  description = "Elastic IP of the host."
  value       = aws_eip.this.public_ip
}

output "private_ip" {
  description = "Private IP inside the VPC, for services other hosts call (for example the model gateway)."
  value       = aws_instance.this.private_ip
}

output "hostname" {
  description = "sslip.io hostname Caddy gets a certificate for, as BOS does today."
  value       = local.hostname
}

output "url" {
  description = "Mission Control URL once BOS is deployed."
  value       = "https://${local.hostname}/mc/"
}

output "role_name" {
  description = "Host role name, to attach extra policies."
  value       = aws_iam_role.host.name
}

output "snapshot_tag" {
  description = "Tag (Snapshot=<value>) on the root disk; aws-ebs-snapshots targets it."
  value       = local.disk_tags.Snapshot
}

# Outputs below follow terraform-aws-modules/ec2-instance: expose what a caller or a person
# restoring by hand needs, so nobody has to look it up in the console.
output "security_group_id" {
  description = "The host's security group, to allow another service in (for example a Week 2 gateway)."
  value       = aws_security_group.host.id
}

output "role_arn" {
  description = "ARN of the host's role, for resource policies that must trust it."
  value       = aws_iam_role.host.arn
}

output "availability_zone" {
  description = "AZ of the host; a snapshot restore must create its volume here."
  value       = aws_instance.this.availability_zone
}

output "root_volume_id" {
  description = "Root EBS volume (Postgres and every Docker volume live on it): what the snapshots copy."
  value       = aws_instance.this.root_block_device[0].volume_id
}
