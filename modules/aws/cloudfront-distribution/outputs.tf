output "distribution_id" {
  description = "Distribution ID (for invalidations)."
  value       = aws_cloudfront_distribution.this.id
}

output "distribution_arn" {
  description = "Distribution ARN (pass to s3-bucket cloudfront_distribution_arns to grant OAC reads)."
  value       = aws_cloudfront_distribution.this.arn
}

output "domain_name" {
  description = "CloudFront domain name viewers use (e.g. d1234.cloudfront.net)."
  value       = aws_cloudfront_distribution.this.domain_name
}

output "oac_id" {
  description = "Origin Access Control ID (null for custom origins)."
  value       = try(aws_cloudfront_origin_access_control.this[0].id, null)
}
