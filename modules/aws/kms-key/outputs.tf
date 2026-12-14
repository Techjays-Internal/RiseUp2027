output "key_arn" {
  description = "Pass to kms_key_arn of the other modules."
  value       = aws_kms_key.this.arn
}
