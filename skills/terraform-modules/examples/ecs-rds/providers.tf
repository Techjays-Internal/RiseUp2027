# Example only: the provider block infra-pilot generates for this root (internal/target/aws.go),
# without the S3 backend, so `terraform init -backend=false && terraform validate` works here.
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.74" }
    random = { source = "hashicorp/random", version = "~> 3.9" }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      app         = "spring-petclinic"
      environment = "dev"
      managed-by  = "infra-pilot"
    }
  }
}

variable "region" {
  description = "AWS region for every resource in this root, passed by infra-pilot as TF_VAR_region. No default."
  type        = string
}
