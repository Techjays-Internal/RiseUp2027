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
  source            = "../../../aws-network"
  name              = "example-dev"
  cidr              = "10.90.0.0/16"
  availability_zone = "us-east-1a"
}

module "secrets" {
  source    = "../../../aws-ssm-secrets"
  prefix    = "/example-dev"
  generated = ["DB_PASSWORD"]
}

module "host" {
  source        = "../.."
  name          = "example-dev"
  bos_env       = "dev"
  ssm_prefix    = module.secrets.prefix
  vpc_id        = module.network.vpc_id
  subnet_id     = module.network.public_subnet_id
  instance_type = "t4g.small"
  swap_gb       = 2
  ingress_cidrs = [] # nothing public; reach it with SSM
}

output "instance_id" {
  description = "The host, for SSM sessions."
  value       = module.host.instance_id
}
