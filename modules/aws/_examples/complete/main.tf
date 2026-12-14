# Complete example: composes every AWS module. Used by `terraform test` against the local emulator.
terraform {
  required_providers {
    aws    = { source = "hashicorp/aws", version = ">= 6.0" }
    random = { source = "hashicorp/random", version = ">= 3.6" }
  }
}

provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
  s3_use_path_style           = true
  # Endpoint from AWS_ENDPOINT_URL (http://localhost:4566)
}

variable "name" {
  type    = string
  default = "modtest"
}

locals {
  tags = { app = var.name, managed-by = "infra-pilot", environment = "test" }
  # The client loops: records secret lengths (never values) and whether it can reach "web" by DNS name.
  client_script = <<-EOT
    while true; do
      echo "token_len=$${#APP_TOKEN} url_len=$${#DATABASE_URL} greeting=$GREETING" > /tmp/env
      if wget -qO /tmp/web http://web.${module.network.namespace_name}; then echo OK > /tmp/dns; else echo FAIL > /tmp/dns; fi
      sleep 5
    done
  EOT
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
  source = "../../ecs-cluster"
  name   = var.name
  tags   = local.tags
}

module "db" {
  source             = "../../rds-database"
  name               = "${var.name}-db"
  engine             = "postgres"
  engine_version     = "19"
  db_name            = "app"
  subnet_ids         = module.network.subnet_ids
  security_group_ids = [module.network.security_group_id]
  kms_key_arn        = module.kms.key_arn
  # Explicit test values (module defaults became protected, OPS-04): the example is applied and destroyed.
  deletion_protection = false
  skip_final_snapshot = true
  tags                = local.tags
}

module "cache" {
  source             = "../../elasticache-redis"
  name               = "${var.name}-cache"
  transit_encryption = false
  subnet_ids         = module.network.subnet_ids
  security_group_ids = [module.network.security_group_id]
  kms_key_arn        = module.kms.key_arn
  tags               = local.tags
}

module "secrets" {
  source      = "../../secretsmanager-secrets"
  prefix      = "${var.name}/test"
  generated   = { "app-token" = { length = 24, special = false } }
  values      = { "database-url" = module.db.connection_url }
  kms_key_arn = module.kms.key_arn
  tags        = local.tags
}

module "web" {
  source             = "../../ecs-service"
  name               = "web"
  cluster_arn        = module.cluster.arn
  cluster_name       = module.cluster.name
  image              = "nginx:1.29-alpine"
  port               = 80
  subnet_ids         = module.network.subnet_ids
  security_group_ids = [module.network.security_group_id]
  namespace_id       = module.network.namespace_id
  kms_key_arn        = module.kms.key_arn
  tags               = local.tags
}

module "client" {
  source             = "../../ecs-service"
  name               = "client"
  cluster_arn        = module.cluster.arn
  cluster_name       = module.cluster.name
  image              = "busybox:1.37"
  command            = ["sh", "-c", local.client_script]
  environment        = { GREETING = "hello" }
  secrets            = { APP_TOKEN = module.secrets.arns["app-token"], DATABASE_URL = module.secrets.arns["database-url"] }
  subnet_ids         = module.network.subnet_ids
  security_group_ids = [module.network.security_group_id]
  namespace_id       = module.network.namespace_id
  kms_key_arn        = module.kms.key_arn
  tags               = local.tags
}

output "namespace" { value = module.network.namespace_name }
output "db_address" { value = module.db.address }
output "cache_address" { value = module.cache.address }
output "secret_arns" { value = module.secrets.arns }
