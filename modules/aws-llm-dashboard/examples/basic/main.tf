# Smallest working use of this module. `terraform init -backend=false && terraform validate`
# runs offline (scripts/ci-checks.sh does it for every example); apply it only in a sandbox.
terraform {
  required_version = ">= 1.11.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.74.0"
    }
  }
}

provider "aws" {
  region              = "us-east-1"
  allowed_account_ids = [var.aws_account_id]
}

variable "aws_account_id" {
  description = "Your sandbox account ID."
  type        = string
}

resource "aws_sns_topic" "alerts" {
  name              = "example-model-alerts"
  kms_master_key_id = "alias/aws/sns"
}

module "dashboard" {
  source          = "../.."
  name            = "example-model"
  region          = "us-east-1"
  environment     = "example"
  models          = ["my-model", "gemini-3.5-flash-lite"]
  p95_latency_ms  = 3000
  alarm_topic_arn = aws_sns_topic.alerts.arn
}

output "dashboard_url" {
  description = "Console link."
  value       = module.dashboard.dashboard_url
}
