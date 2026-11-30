terraform {
  required_version = ">= 1.11.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.7"
    }
  }

  # Partial configuration: bucket, key and region come from backend.hcl (gitignored; copy backend.hcl.example).
  # `terraform init -backend-config=backend.hcl`, which scripts/deploy.sh does for you.
  backend "s3" {}
}
