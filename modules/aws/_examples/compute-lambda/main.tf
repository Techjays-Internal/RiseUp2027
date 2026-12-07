# Composition: customer-managed key + Lambda function + HTTP API in front of it.
# Used by `terraform test` against the local emulator (AWS_ENDPOINT_URL=http://localhost:4566).
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws     = { source = "hashicorp/aws", version = ">= 6.0" }
    archive = { source = "hashicorp/archive", version = ">= 2.4" }
  }
}

provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
}

variable "name" {
  description = "Name prefix for the example resources."
  type        = string
  default     = "agc-fn"
}

locals {
  tags = { app = var.name, environment = "test", managed-by = "infra-pilot" }
}

data "archive_file" "app" {
  type        = "zip"
  source_file = "${path.module}/app/app.py"
  output_path = "${path.module}/.build/app.zip"
}

module "kms" {
  source = "../../kms-key"
  name   = var.name
  tags   = local.tags
}

module "function" {
  source           = "../../lambda-function"
  name             = var.name
  filename         = data.archive_file.app.output_path
  source_code_hash = data.archive_file.app.output_base64sha256
  runtime          = "python3.13"
  handler          = "app.handler"
  environment      = { GREETING = "hello from infra-pilot" }
  kms_key_arn      = module.kms.key_arn
  tags             = local.tags
}

module "api" {
  source               = "../../apigateway-http-api"
  name                 = var.name
  lambda_invoke_arn    = module.function.invoke_arn
  lambda_function_name = module.function.function_name
  routes               = ["GET /hello"]
  authorization_type   = "NONE" # deliberately public for the example; the module default is AWS_IAM
  kms_key_arn          = module.kms.key_arn
  tags                 = local.tags
}

output "api_endpoint" {
  description = "Base URL of the HTTP API."
  value       = module.api.api_endpoint
}

output "api_id" {
  description = "HTTP API identifier."
  value       = module.api.api_id
}

output "local_invoke_url" {
  description = "Invoke URL on the local emulator (Floci serves HTTP APIs at /execute-api/<id>/<stage>)."
  value       = "http://localhost:4566/execute-api/${module.api.api_id}/$default"
}

output "function_name" {
  description = "Lambda function name."
  value       = module.function.function_name
}
