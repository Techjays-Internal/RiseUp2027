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
  description = "The instance the deploy role may run commands on."
  type        = string
}

module "deploy_role" {
  source         = "../.."
  name           = "example-dev"
  github_subject = "repo:example-org/example-app:ref:refs/heads/main" # exact: wildcards fail validation
  instance_arn   = "arn:aws:ec2:us-east-1:${var.aws_account_id}:instance/${var.instance_id}"
}

output "role_arn" {
  description = "Put this in the workflow's aws-actions/configure-aws-credentials step."
  value       = module.deploy_role.role_arn
}
