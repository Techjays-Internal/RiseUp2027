output "function_name" {
  description = "Function name (health check: aws lambda invoke --function-name)."
  value       = aws_lambda_function.this.function_name
}

output "function_arn" {
  description = "Function ARN."
  value       = aws_lambda_function.this.arn
}

output "invoke_arn" {
  description = "Invoke ARN, for API Gateway integrations."
  value       = aws_lambda_function.this.invoke_arn
}

output "role_name" {
  description = "Execution role name, to attach further least-privilege policies."
  value       = aws_iam_role.this.name
}

output "log_group" {
  description = "CloudWatch log group of the function."
  value       = aws_cloudwatch_log_group.this.name
}

output "alias_arn" {
  description = "ARN of the alias (null unless versions are published); invoke it to use provisioned concurrency."
  value       = local.publish ? aws_lambda_alias.this[0].arn : null
}

output "alias_invoke_arn" {
  description = "Invoke ARN of the alias for API Gateway integrations (null unless versions are published)."
  value       = local.publish ? aws_lambda_alias.this[0].invoke_arn : null
}
