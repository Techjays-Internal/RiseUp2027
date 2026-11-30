output "role_arn" {
  description = "ARN of the deploy role, for the workflow's aws-actions/configure-aws-credentials step."
  value       = aws_iam_role.ops.arn
}
