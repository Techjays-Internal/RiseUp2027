# Integration test against the local emulator (AWS_ENDPOINT_URL=http://localhost:4566).
# Fixture: tests/fixtures/app.zip contains tests/fixtures/app.py (returns HTTP 200 JSON).
provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
}

run "function" {
  command = apply

  variables {
    name             = "agc-lambda-test"
    filename         = "tests/fixtures/app.zip"
    source_code_hash = filebase64sha256("tests/fixtures/app.zip")
    environment      = { LOG_LEVEL = "info" }
    tags             = { managed-by = "infra-pilot", test = "lambda-function" }
  }

  assert {
    condition     = output.function_name == "agc-lambda-test"
    error_message = "function name is wrong"
  }
  assert {
    condition     = aws_lambda_function.this.tracing_config[0].mode == "Active"
    error_message = "X-Ray tracing must be active"
  }
  assert {
    condition     = length(output.invoke_arn) > 0
    error_message = "invoke ARN missing"
  }
}
