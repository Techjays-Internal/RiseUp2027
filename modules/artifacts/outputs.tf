output "bucket_name" {
  description = "Where scripts/release.py uploads release bundles (releases/<release id>/)."
  value       = aws_s3_bucket.this.id
}

output "bucket_arn" {
  description = "ARN of the bucket."
  value       = aws_s3_bucket.this.arn
}

output "read_policy_json" {
  description = "IAM policy that reads releases/* and decrypts through S3 only. Attach it to the host role."
  value       = data.aws_iam_policy_document.read.json
}
