# Integration test against the local emulator (AWS_ENDPOINT_URL=http://localhost:4566).
provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
}

run "backend" {
  command = apply
  module {
    source = "../lambda-function"
  }
  variables {
    name             = "agc-apigw-fn"
    filename         = "../lambda-function/tests/fixtures/app.zip"
    source_code_hash = filebase64sha256("../lambda-function/tests/fixtures/app.zip")
  }
}

run "api" {
  command = apply

  variables {
    name                 = "agc-apigw-test"
    lambda_invoke_arn    = run.backend.invoke_arn
    lambda_function_name = run.backend.function_name
    routes               = ["GET /health", "ANY /{proxy+}"]
    authorization_type   = "NONE"
  }

  assert {
    condition     = can(regex("^https?://", output.api_endpoint))
    error_message = "API endpoint is not a URL"
  }
  assert {
    condition     = length(aws_apigatewayv2_route.this) == 2
    error_message = "expected 2 routes"
  }
}
