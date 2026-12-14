# Reference app composed only from the module library:
# KMS -> VPC -> ECS cluster -> ALB -> ECS service, with RDS PostgreSQL and its URL in Secrets Manager.

locals {
  name = "${var.app}-${var.environment}"
  tags = { app = var.app, environment = var.environment, managed-by = "terraform" }
}

# Customer-managed key for logs, secrets and the database
module "kms" {
  source = "../../modules/aws/kms-key"

  name                    = local.name
  deletion_window_in_days = var.kms_deletion_window_days
  tags                    = local.tags
}

# Private subnets for tasks and the database, public subnets for the load balancer only
module "network" {
  source = "../../modules/aws/vpc-network"

  name               = local.name
  public_subnets     = true
  az_count           = var.az_count
  nat_gateway_per_az = var.nat_gateway_per_az
  log_retention_days = var.log_retention_days
  kms_key_arn        = module.kms.key_arn
  tags               = local.tags
}

# Fargate cluster
module "ecs_cluster" {
  source = "../../modules/aws/ecs-cluster"

  name = local.name
  tags = local.tags
}

# Internet-facing load balancer in front of the web service
module "alb" {
  source = "../../modules/aws/alb-load-balancer"

  name                = local.name
  vpc_id              = module.network.vpc_id
  subnet_ids          = module.network.public_subnet_ids
  internet_facing     = true
  allowed_cidrs       = var.allowed_cidrs
  certificate_arn     = var.certificate_arn
  target_type         = "ip"
  target_port         = var.container_port
  health_check_path   = var.health_check_path
  access_logs_bucket  = var.alb_access_logs_bucket
  deletion_protection = var.alb_deletion_protection
  tags                = local.tags
}

# Managed PostgreSQL in the private subnets
module "db" {
  source = "../../modules/aws/rds-database"

  name                  = local.name
  engine                = "postgres"
  engine_version        = var.db_engine_version
  instance_class        = var.db_instance_class
  allocated_storage     = var.db_allocated_storage
  db_name               = "app"
  subnet_ids            = module.network.subnet_ids
  security_group_ids    = [module.network.security_group_id]
  multi_az              = var.db_multi_az
  deletion_protection   = var.db_deletion_protection
  skip_final_snapshot   = !var.db_deletion_protection # same coupling as before the module split them (OPS-04)
  backup_retention_days = var.db_backup_retention_days
  kms_key_arn           = module.kms.key_arn
  tags                  = local.tags
}

# Database URL as a secret; the service receives it only through the secrets input
module "secrets" {
  source = "../../modules/aws/secretsmanager-secrets"

  prefix = "${var.app}/${var.environment}"
  values = {
    "db-url" = module.db.connection_url
  }
  kms_key_arn             = module.kms.key_arn
  recovery_window_in_days = var.secrets_recovery_window_days
  tags                    = local.tags
}

# Web service on Fargate, registered in the load balancer's target group.
# Tasks run in the private subnets of every zone, so desired_count >= 2 spreads them across zones.
module "web" {
  source = "../../modules/aws/ecs-service"

  name               = "web"
  cluster_arn        = module.ecs_cluster.arn
  cluster_name       = module.ecs_cluster.name
  image              = var.image
  port               = var.container_port
  cpu                = var.task_cpu
  memory             = var.task_memory
  desired_count      = var.desired_count
  subnet_ids         = module.network.subnet_ids
  security_group_ids = [module.network.security_group_id]
  namespace_id       = module.network.namespace_id
  target_group_arn   = module.alb.target_group_arn
  environment = {
    APP_ENV = var.environment
  }
  secrets = {
    DATABASE_URL = module.secrets.arns["db-url"]
  }
  log_retention_days = var.log_retention_days
  kms_key_arn        = module.kms.key_arn
  tags               = local.tags
}
