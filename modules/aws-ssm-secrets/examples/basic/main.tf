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

module "secrets" {
  source    = "../.."
  prefix    = "/example-dev"
  generated = ["DB_PASSWORD"] # random, write-only: never in state
  manual    = ["API_TOKEN"]   # created as "unset"; a person fills it
  plain     = { LOG_LEVEL = "info" }
}

output "to_fill" {
  description = "Parameters a person must set."
  value       = module.secrets.manual_names
}
