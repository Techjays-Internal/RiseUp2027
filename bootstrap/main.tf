# One-time setup of a sandbox account, run by a person with administrator credentials for that sandbox:
#   - the S3 state bucket every environment uses (locking by lock file, no DynamoDB)
#   - the GitHub OIDC provider, the read-only plan role, one apply role per environment and the permissions boundary
# Its own state is local (terraform.tfstate here, gitignored): it creates the bucket the others use. Back the file up
# or re-import if lost; it holds no secret values.

terraform {
  required_version = ">= 1.11.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "aws_account_id" {
  description = "Your sandbox account. Set TF_VAR_aws_account_id in .env."
  type        = string
}

variable "region" {
  description = "Sandbox region (us-east-1: env-from-ssm.py hard-codes it). Set in bootstrap/terraform.tfvars."
  type        = string
}

variable "owner" {
  description = "Owner tag."
  type        = string
  default     = "riseup-devops-bootcamp"
}

variable "github_repository" {
  description = "owner/repo of this repository on GitHub, for the pipeline's OIDC roles. Null: state bucket only."
  type        = string
  default     = null
}

variable "create_oidc_provider" {
  description = "False if the sandbox account already has a GitHub OIDC provider."
  type        = bool
  default     = true
}

variable "existing_oidc_provider_arn" {
  description = "The existing provider's ARN, when create_oidc_provider is false."
  type        = string
  default     = null
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.aws_account_id]

  default_tags {
    tags = {
      Project     = "bos-v1.5"
      Environment = "shared"
      Owner       = var.owner
      ManagedBy   = "terraform"
      Repository  = "devops-infra-bos-deploy/bootstrap"
    }
  }
}

module "state" {
  source = "../modules/state-backend"

  bucket_name = "bos-tfstate-${var.aws_account_id}"
}

module "github_oidc" {
  source = "../modules/github-oidc"
  count  = var.github_repository == null ? 0 : 1

  account_id                 = var.aws_account_id
  github_repository          = var.github_repository
  environments               = ["dev", "staging"]
  state_bucket_name          = module.state.bucket_name
  create_oidc_provider       = var.create_oidc_provider
  existing_oidc_provider_arn = var.existing_oidc_provider_arn
}

output "state_bucket" {
  description = "Put this in each environment's backend.hcl."
  value       = module.state.bucket_name
}

output "plan_role_arn" {
  description = "GitHub secret AWS_PLAN_ROLE_ARN."
  value       = try(module.github_oidc[0].plan_role_arn, null)
}

output "apply_role_arns" {
  description = "GitHub environment secrets AWS_APPLY_ROLE_ARN (bos-dev, bos-staging)."
  value       = try(module.github_oidc[0].apply_role_arns, null)
}

output "permissions_boundary_arn" {
  description = "TF_VAR_permissions_boundary_arn for the environments."
  value       = try(module.github_oidc[0].permissions_boundary_arn, null)
}

output "oidc_provider_arn" {
  description = "TF_VAR_github_oidc_provider_arn for the environments."
  value       = try(module.github_oidc[0].oidc_provider_arn, null)
}
