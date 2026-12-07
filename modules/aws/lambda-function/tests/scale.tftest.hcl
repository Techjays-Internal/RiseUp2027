# Offline plan tests of the scaling inputs (mock providers: no emulator or credentials needed).
mock_provider "aws" {
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }
}

variables {
  name             = "agc-lambda-scale"
  filename         = "tests/fixtures/app.zip"
  source_code_hash = filebase64sha256("tests/fixtures/app.zip")
}

run "defaults_unpublished_no_alias" {
  command = plan
  assert {
    condition     = aws_lambda_function.this.publish == false && length(aws_lambda_alias.this) == 0
    error_message = "defaults must not publish versions or create an alias"
  }
  assert {
    condition     = length(aws_lambda_provisioned_concurrency_config.this) == 0 && length(aws_lambda_function_event_invoke_config.this) == 0
    error_message = "no provisioned concurrency or event invoke config by default"
  }
  assert {
    condition     = aws_lambda_function.this.reserved_concurrent_executions == -1
    error_message = "reserved concurrency default changed"
  }
}

run "provisioned_concurrency_and_async_limits" {
  command = plan
  variables {
    provisioned_concurrent_executions = 2
    maximum_retry_attempts            = 0
    maximum_event_age_in_seconds      = 600
  }
  assert {
    condition     = aws_lambda_function.this.publish && aws_lambda_alias.this[0].name == "live"
    error_message = "provisioned concurrency must publish versions behind the live alias"
  }
  assert {
    condition     = aws_lambda_provisioned_concurrency_config.this[0].provisioned_concurrent_executions == 2
    error_message = "provisioned concurrency not configured"
  }
  assert {
    condition     = aws_lambda_function_event_invoke_config.this[0].maximum_retry_attempts == 0
    error_message = "async retry limit not configured"
  }
}
