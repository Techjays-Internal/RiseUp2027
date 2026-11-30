output "volume_id" {
  description = "The data volume (pass to compute.data_volume_id)."
  value       = aws_ebs_volume.data.id
}

output "volume_arn" {
  description = "ARN of the data volume."
  value       = aws_ebs_volume.data.arn
}

output "size_gb" {
  description = "Size in GB (for the cost estimate)."
  value       = aws_ebs_volume.data.size
}
