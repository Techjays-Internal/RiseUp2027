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

module "network" {
  source            = "../.."
  name              = "example-dev"
  cidr              = "10.90.0.0/16"
  availability_zone = "us-east-1a"
}

output "vpc_id" {
  description = "The new VPC."
  value       = module.network.vpc_id
}
