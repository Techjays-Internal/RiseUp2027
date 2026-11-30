output "document_name" {
  description = "SSM document to run on the host (scripts/app.sh)."
  value       = aws_ssm_document.app.name
}

output "document_arn" {
  description = "ARN of the SSM document."
  value       = aws_ssm_document.app.arn
}
