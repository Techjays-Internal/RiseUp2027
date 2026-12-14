# Composition: KMS key + network + EKS cluster + an nginx workload deployed through the Kubernetes API.
# Used by `terraform test` against the local emulator. Floci runs the cluster as a real k3s container
# and exposes its API on https://localhost:<port> with a CA it signs.
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws        = { source = "hashicorp/aws", version = ">= 6.0" }
    kubernetes = { source = "hashicorp/kubernetes", version = ">= 2.35" }
  }
}

provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
}

variable "name" {
  description = "Name prefix for the example resources."
  type        = string
  default     = "agc-eks"
}

locals {
  tags = { app = var.name, environment = "test", managed-by = "infra-pilot" }
}

module "kms" {
  source = "../../kms-key"
  name   = var.name
  tags   = local.tags
}

module "network" {
  source      = "../../vpc-network"
  name        = var.name
  kms_key_arn = module.kms.key_arn
  tags        = local.tags
}

module "cluster" {
  source             = "../../eks-cluster"
  name               = var.name
  subnet_ids         = module.network.subnet_ids
  security_group_ids = [module.network.security_group_id]
  kms_key_arn        = module.kms.key_arn
  tags               = local.tags
}

# The emulator rejects its shared public test keys for cluster-admin, so the example uses a
# dedicated IAM user whose key signs `aws eks get-token`. On AWS, use your own identity instead.
resource "aws_iam_user" "deployer" {
  name = "${var.name}-deployer"
  tags = local.tags
}

resource "aws_iam_access_key" "deployer" {
  user = aws_iam_user.deployer.name
}

provider "kubernetes" {
  host                   = module.cluster.endpoint
  cluster_ca_certificate = base64decode(module.cluster.certificate_authority)
  exec {
    api_version = "client.authentication.k8s.io/v1beta1"
    command     = "aws"
    args        = ["eks", "get-token", "--cluster-name", module.cluster.cluster_name, "--output", "json"]
    env = {
      AWS_ACCESS_KEY_ID     = aws_iam_access_key.deployer.id
      AWS_SECRET_ACCESS_KEY = aws_iam_access_key.deployer.secret
      AWS_REGION            = "us-east-1"
    }
  }
}

module "web" {
  source          = "../../eks-workload"
  name            = "web"
  image           = "nginxinc/nginx-unprivileged:1.29-alpine"
  port            = 8080
  health_path     = "/"
  run_as_non_root = true
  writable_paths  = ["/tmp"]
  labels          = { app = var.name }

  depends_on = [module.cluster]
}

output "cluster_name" {
  description = "EKS cluster name."
  value       = module.cluster.cluster_name
}

output "cluster_endpoint" {
  description = "Kubernetes API endpoint."
  value       = module.cluster.endpoint
}

output "web_endpoint" {
  description = "In-cluster address of the web service."
  value       = "${module.web.cluster_dns}:8080"
}
