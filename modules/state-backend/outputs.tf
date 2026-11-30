output "bucket_name" {
  description = "State bucket name, for each environment's backend.hcl."
  value       = aws_s3_bucket.state.bucket
}

output "bucket_arn" {
  description = "State bucket ARN."
  value       = aws_s3_bucket.state.arn
}

output "kms_key_arn" {
  description = "Key that encrypts the state."
  value       = aws_kms_key.state.arn
}
