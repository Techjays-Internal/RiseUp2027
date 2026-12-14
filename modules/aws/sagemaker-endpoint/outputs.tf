output "endpoint_name" {
  description = "Endpoint name (InvokeEndpoint EndpointName)."
  value       = aws_sagemaker_endpoint.this.name
}

output "endpoint_arn" {
  description = "Endpoint ARN, for a caller's sagemaker:InvokeEndpoint permission (e.g. ecs-service task_policy_statements)."
  value       = aws_sagemaker_endpoint.this.arn
}

output "invoke_url" {
  description = "SageMaker runtime URL of the endpoint (POST, SigV4-signed)."
  value       = "https://runtime.sagemaker.${local.region}.amazonaws.com/endpoints/${aws_sagemaker_endpoint.this.name}/invocations"
}

output "model_name" {
  description = "Name of the current SageMaker model."
  value       = aws_sagemaker_model.this.name
}

output "role_arn" {
  description = "Execution role SageMaker uses to pull the image and artefact and write logs."
  value       = aws_iam_role.this.arn
}

output "log_group" {
  description = "Log group of the endpoint's containers."
  value       = aws_cloudwatch_log_group.this.name
}

output "autoscaling_enabled" {
  description = "Whether Application Auto Scaling manages the instance count (autoscaling_max_count set)."
  value       = local.autoscaling
}
