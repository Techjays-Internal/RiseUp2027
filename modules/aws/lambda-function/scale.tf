# Versions, alias, provisioned concurrency and asynchronous-invocation limits (all optional).
locals {
  publish = var.publish || var.provisioned_concurrent_executions != null
}

resource "aws_lambda_alias" "this" {
  count            = local.publish ? 1 : 0
  name             = var.alias_name
  function_name    = aws_lambda_function.this.function_name
  function_version = aws_lambda_function.this.version
}

resource "aws_lambda_provisioned_concurrency_config" "this" {
  count                             = var.provisioned_concurrent_executions == null ? 0 : 1
  function_name                     = aws_lambda_function.this.function_name
  qualifier                         = aws_lambda_alias.this[0].name
  provisioned_concurrent_executions = var.provisioned_concurrent_executions
}

resource "aws_lambda_function_event_invoke_config" "this" {
  count                        = var.maximum_retry_attempts == null && var.maximum_event_age_in_seconds == null ? 0 : 1
  function_name                = aws_lambda_function.this.function_name
  maximum_retry_attempts       = var.maximum_retry_attempts
  maximum_event_age_in_seconds = var.maximum_event_age_in_seconds
}
