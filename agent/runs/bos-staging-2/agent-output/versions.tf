terraform {
  required_version = ">= 1.11.0"

  # bucket, key, region, use_lockfile and encrypt come from scripts/aws/tf.sh (config.aws.env).
  backend "s3" {}

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.74.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "3.7.2"
    }
  }
}

provider "aws" {
  region = var.region

  # The sandbox and nothing else: a wrong profile fails at plan time instead of touching
  # a client's or BOS's production account.
  allowed_account_ids = [var.aws_account_id]

  default_tags {
    tags = {
      project    = "bos"
      env        = "staging"
      managed-by = "terraform"
      program    = "rise-up-2027"
      repo       = "riseup-infra"
    }
  }
}
