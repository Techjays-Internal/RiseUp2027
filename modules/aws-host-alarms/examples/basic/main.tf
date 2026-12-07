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

variable "instance_id" {
  description = "The instance to watch."
  type        = string
}

module "alarms" {
  source      = "../.."
  name        = "example-dev"
  instance_id = var.instance_id
}

output "topic_arn" {
  description = "Alarm topic, for other modules' alarms."
  value       = module.alarms.topic_arn
}
