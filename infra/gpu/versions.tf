terraform {
  required_version = ">= 1.11.0"

  # Partial config: scripts/tf.sh passes bucket, key, region and use_lockfile from config.env.
  backend "s3" {}

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region

  # The provider refuses any other account, whatever profile the shell is signed in to.
  allowed_account_ids = [var.aws_account_id]

  default_tags {
    tags = {
      project    = "bos"
      component  = "llm-serving"
      env        = var.env
      managed-by = "terraform"
      program    = "rise-up-2027"
      week       = "2"
    }
  }
}
