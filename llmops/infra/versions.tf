terraform {
  required_version = ">= 1.10" # the library modules require 1.10+
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.0" }
    random = { source = "hashicorp/random", version = ">= 3.6" } # required by modules/aws/kms-key
  }
  # State is local on purpose (bootstrap root, single operator); see README "State".
  # To move it to the shared S3 state bucket, uncomment the next line and run the
  # `terraform init -migrate-state` command in the README.
  # backend "s3" {}
}

# Region and credentials come from the environment (AWS_PROFILE, AWS_REGION), like every other
# root in this repository; nothing is hard-coded here. The live stack is in us-east-1.
provider "aws" {
  default_tags {
    tags = {
      Project   = "infra-pilot-week2"
      ManagedBy = "terraform"
    }
  }
}
