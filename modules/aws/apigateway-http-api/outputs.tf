output "api_endpoint" {
  description = "Base URL of the API (health check: GET <api_endpoint>/<path>)."
  value       = aws_apigatewayv2_api.this.api_endpoint
}

output "api_id" {
  description = "API identifier."
  value       = aws_apigatewayv2_api.this.id
}

output "execution_arn" {
  description = "Execution ARN, for IAM policies and permissions."
  value       = aws_apigatewayv2_api.this.execution_arn
}
