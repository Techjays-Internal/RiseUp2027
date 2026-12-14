# Example output of the generation step for deploy.yaml in this folder (deployments/static-site/terraform/main.tf).
# The generator writes library sources as a placeholder that infra-pilot rewrites to a relative path;
# this copy uses the relative paths from this folder so it validates as it stands (ci-validate.sh).
# providers.tf and the backend are generated deterministically and are not part of the AI output.

variable "images" {
  description = "Images built by infra-pilot for services with a build section: service name => image reference."
  type        = map(string)
  default     = {}
}

locals {
  tags = {
    app         = "static-site"
    environment = "dev"
    managed-by  = "infra-pilot"
  }
}

# Customer-managed key used by every module that accepts one
module "kms" {
  source = "../../../../modules/aws/kms-key"

  name = "static-site"
  tags = local.tags
}

# VPC with private subnets for tasks and public subnets for the internet-facing ALB
module "network" {
  source = "../../../../modules/aws/vpc-network"

  name           = "static-site"
  public_subnets = true
  kms_key_arn    = module.kms.key_arn
  tags           = local.tags
}

# ECS cluster hosting the Fargate service
module "ecs_cluster" {
  source = "../../../../modules/aws/ecs-cluster"

  name = "static-site"
  tags = local.tags
}

# Public Application Load Balancer in front of the web service
module "alb" {
  source = "../../../../modules/aws/alb-load-balancer"

  name                = "static-site-web"
  vpc_id              = module.network.vpc_id
  subnet_ids          = module.network.public_subnet_ids
  internet_facing     = true
  allowed_cidrs       = ["0.0.0.0/0"]
  target_type         = "ip"
  target_port         = 80
  health_check_path   = "/"
  deletion_protection = true
  tags                = local.tags
}

# Static site served by nginx on Fargate (runtime override: serverless-container)
module "web" {
  source = "../../../../modules/aws/ecs-service"

  name                      = "web"
  cluster_arn               = module.ecs_cluster.arn
  cluster_name              = module.ecs_cluster.name
  image                     = var.images["web"]
  port                      = 80
  cpu                       = 256
  memory                    = 512
  desired_count             = 1
  subnet_ids                = module.network.subnet_ids
  security_group_ids        = [module.network.security_group_id]
  namespace_id              = module.network.namespace_id
  service_connect_namespace = module.network.namespace_arn
  target_group_arn          = module.alb.target_group_arn
  read_only_root_filesystem = false
  kms_key_arn               = module.kms.key_arn
  tags                      = local.tags
}

output "endpoints" {
  description = "Service name => public URL."
  value = {
    web = "http://${module.alb.dns_name}"
  }
}

output "cluster_name" {
  description = "ECS cluster name."
  value       = module.ecs_cluster.name
}

output "namespace" {
  description = "Cloud Map namespace used for service discovery."
  value       = module.network.namespace_name
}
