provider "aws" {
  region = var.region

  # Terraform refuses to run against any account but your sandbox: a wrong profile (the BOS account, say) fails at
  # plan time instead of creating anything.
  allowed_account_ids = [var.aws_account_id]

  default_tags {
    tags = {
      Project     = "bos-v1.5"
      Environment = local.environment
      Owner       = var.owner
      ManagedBy   = "terraform"
      Repository  = "devops-infra-bos-deploy/envs/${local.environment}"
    }
  }
}
