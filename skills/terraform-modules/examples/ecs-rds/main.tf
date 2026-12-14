# Second worked example: ECS Fargate service + managed RDS PostgreSQL, with the database password in
# Secrets Manager. Copied from deployments/spring-petclinic/terraform/main.tf (generated from the
# deploy.yaml in this folder); module sources are relative to this folder so it validates as it stands.
# Points to notice: one kms key for every module; RDS and tasks in the private subnets, only the ALB
# public; the password reaches the task only through `secrets` (never `environment`); the dev database
# opts out of deletion protection explicitly (module defaults are protected).

variable "images" {
  description = "Images built by infra-pilot for services with a build section: service name => image reference."
  type        = map(string)
  default     = {}
}

locals {
  tags = {
    app         = "spring-petclinic"
    environment = "dev"
    managed-by  = "infra-pilot"
  }
}

# Customer-managed KMS key shared by every module that supports encryption
module "kms" {
  source = "../../../../modules/aws/kms-key"

  name = "spring-petclinic"
  tags = local.tags
}

# VPC with private subnets for tasks and RDS, public subnets for the internet-facing ALB
module "network" {
  source = "../../../../modules/aws/vpc-network"

  name           = "spring-petclinic"
  public_subnets = true
  kms_key_arn    = module.kms.key_arn
  tags           = local.tags
}

# ECS cluster for the Fargate services
module "ecs_cluster" {
  source = "../../../../modules/aws/ecs-cluster"

  name = "spring-petclinic"
  tags = local.tags
}

# Managed PostgreSQL 16 database in the private subnets
module "postgres" {
  source = "../../../../modules/aws/rds-database"

  name               = "spring-petclinic-postgres"
  engine             = "postgres"
  engine_version     = "16"
  db_name            = "petclinic"
  username           = "petclinic"
  subnet_ids         = module.network.subnet_ids
  security_group_ids = [module.network.security_group_id]
  kms_key_arn        = module.kms.key_arn
  # Explicit dev values (module defaults became protected, OPS-04): disposable dev database.
  deletion_protection = false
  skip_final_snapshot = true
  tags                = local.tags
}

# Application secrets: the database password, composed from the managed database
module "secrets" {
  source = "../../../../modules/aws/secretsmanager-secrets"

  prefix = "spring-petclinic/dev"
  values = {
    "postgres-password" = module.postgres.password
  }
  kms_key_arn = module.kms.key_arn
  tags        = local.tags
}

# Internet-facing load balancer in front of the petclinic service
module "alb" {
  source = "../../../../modules/aws/alb-load-balancer"

  name                = "spring-petclinic"
  vpc_id              = module.network.vpc_id
  subnet_ids          = module.network.public_subnet_ids
  internet_facing     = true
  allowed_cidrs       = ["0.0.0.0/0"]
  target_type         = "ip"
  target_port         = 8080
  health_check_path   = "/readyz"
  deletion_protection = true
  tags                = local.tags
}

# Spring PetClinic application on Fargate
module "petclinic" {
  source = "../../../../modules/aws/ecs-service"

  name                              = "petclinic"
  cluster_arn                       = module.ecs_cluster.arn
  cluster_name                      = module.ecs_cluster.name
  image                             = var.images["petclinic"]
  port                              = 8080
  cpu                               = 512
  memory                            = 1024
  desired_count                     = 1
  subnet_ids                        = module.network.subnet_ids
  security_group_ids                = [module.network.security_group_id]
  namespace_id                      = module.network.namespace_id
  service_connect_namespace         = module.network.namespace_arn
  target_group_arn                  = module.alb.target_group_arn
  health_check_grace_period_seconds = 300
  kms_key_arn                       = module.kms.key_arn
  environment = {
    SPRING_PROFILES_ACTIVE     = "postgres"
    SPRING_APPLICATION_JSON    = jsonencode({ "management.endpoint.health.probes.add-additional-paths" = true })
    POSTGRES_HOST              = module.postgres.address
    SPRING_DATASOURCE_URL      = "jdbc:postgresql://${module.postgres.address}:${module.postgres.port}/petclinic"
    SPRING_DATASOURCE_USERNAME = "petclinic"
  }
  secrets = {
    SPRING_DATASOURCE_PASSWORD = module.secrets.arns["postgres-password"]
  }
  tags = local.tags
}

output "endpoints" {
  value = {
    petclinic = "http://${module.alb.dns_name}"
  }
}

output "cluster_name" {
  value = module.ecs_cluster.name
}

output "namespace" {
  value = module.network.namespace_name
}
