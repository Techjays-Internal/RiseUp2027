# Example root for the blocked-plan regression test (plan only, never applied).
# Same provider settings as a generated real-AWS root, with local state instead of the S3 backend.
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.74" }
    random = { source = "hashicorp/random", version = "~> 3.9" }
  }
}

provider "aws" {
  region = "us-east-1"

  default_tags {
    tags = {
      app         = "bedrock-wildcard-demo"
      environment = "dev"
      managed-by  = "infra-pilot"
    }
  }
}
