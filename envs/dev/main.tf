# BOS dev: like today's dev server (BOS docs/DEV-SERVER.md), at the 4 GB BOS's docs ask for (D66). A Graviton host,
# office hours, a $40 budget, daily snapshots, the fake model. Built from the same modules as staging; only the values differ.
#
# Environment spec
#   Name:     dev (resource prefix bos-dev, SSM prefix /bos-dev, KMS alias/bos-dev)
#   Region:   us-east-1 (env-from-ssm.py hard-codes it)
#   Modules:  kms, network, security, storage, secrets, compute, backup, monitoring, scheduler, registry, image-build, app-deploy
#             (+ ops-access when a GitHub repository is set)
#   Cost:     scripts/cost_estimate.py prints the figure for the actual plan before every approval

locals {
  environment = "dev"
  name        = "bos-${local.environment}"
}

module "kms" {
  source = "../../modules/kms"

  name                    = local.name
  account_id              = var.aws_account_id
  deletion_window_in_days = 7 # sandbox: a deleted key is gone after a week
}

module "network" {
  source = "../../modules/network"

  name                     = local.name
  cidr_block               = "10.40.0.0/16"
  availability_zones       = [var.availability_zone]
  kms_key_arn              = module.kms.key_arn
  flow_log_retention_days  = 14
  permissions_boundary_arn = var.permissions_boundary_arn
}

module "security" {
  source = "../../modules/security"

  name          = local.name
  vpc_id        = module.network.vpc_id
  ingress_cidrs = var.ingress_cidrs
}

module "storage" {
  source = "../../modules/storage"

  name               = local.name
  availability_zone  = var.availability_zone
  size_gb            = 30 # four pulled images (+ room to build on the host if the registry is ever unset) + Postgres
  kms_key_arn        = module.kms.key_arn
  snapshot_tag_value = local.name
  final_snapshot     = false # sandbox dev: teardown means gone (daily snapshots still age out); staging keeps one
}

module "artifacts" {
  source = "../../modules/artifacts"

  bucket_name = "${local.name}-artifacts-${var.aws_account_id}"
  kms_key_arn = module.kms.key_arn
  region      = var.region
}

module "registry" {
  source = "../../modules/registry"

  name        = local.name
  kms_key_arn = module.kms.key_arn
}

module "image_build" {
  source = "../../modules/image-build"

  name                      = local.name
  account_id                = var.aws_account_id
  region                    = var.region
  kms_key_arn               = module.kms.key_arn
  artifacts_bucket          = module.artifacts.bucket_name
  read_releases_policy_json = module.artifacts.read_policy_json
  registry                  = module.registry.registry
  repository_prefix         = module.registry.repository_prefix
  images                    = module.registry.images
  push_policy_json          = module.registry.push_policy_json
  permissions_boundary_arn  = var.permissions_boundary_arn
}

module "secrets" {
  source = "../../modules/secrets"

  parameter_prefix = "/${local.name}"
  account_id       = var.aws_account_id
  kms_key_arn      = module.kms.key_arn
  settings = {
    BRAIN_MODEL = "fake" # no model key in the sandbox
  }
}

module "compute" {
  source = "../../modules/compute"

  name                       = local.name
  bos_env                    = "dev"
  ssm_prefix                 = module.secrets.parameter_prefix
  vpc_id                     = module.network.vpc_id
  subnet_id                  = module.network.public_subnet_ids[0]
  security_group_ids         = [module.security.security_group_id]
  attach_data_volume         = true
  data_volume_id             = module.storage.volume_id
  instance_type              = "t4g.medium" # 4 GB RAM: "give v1.5 at least 4 GB" (D66)
  swap_size_gb               = 2            # a small cushion; images are pulled, not built, on the host (D63)
  root_volume_size_gb        = 20           # OS only; Docker data is on the storage volume
  kms_key_arn                = module.kms.key_arn
  ami_id                     = var.ami_id
  parameter_read_policy_json = module.secrets.read_policy_json
  additional_policies = {
    read-release-bundles = module.artifacts.read_policy_json
    pull-images          = module.registry.pull_policy_json
  }
  permissions_boundary_arn = var.permissions_boundary_arn
  snapshot_tag_value       = local.name
  termination_protection   = false # sandbox: teardown must work in one approved step
  sandbox_compose_overlay  = file("${path.module}/../../compose/docker-compose.sandbox.yml")
}

module "backup" {
  source = "../../modules/backup"

  name                     = local.name
  snapshot_tag_value       = local.name
  daily_retain_count       = 7
  enable_frequent          = false
  permissions_boundary_arn = var.permissions_boundary_arn
}

module "monitoring" {
  source = "../../modules/monitoring"

  name               = local.name
  environment        = local.environment
  instance_id        = module.compute.instance_id
  kms_key_arn        = module.kms.key_arn
  alarm_emails       = var.alarm_emails
  auto_recover       = false
  monthly_budget_usd = var.monthly_budget_usd
}

module "scheduler" {
  source = "../../modules/scheduler"

  name                     = local.name
  instance_id              = module.compute.instance_id
  instance_arn             = module.compute.instance_arn
  kms_key_arn              = module.kms.key_arn
  permissions_boundary_arn = var.permissions_boundary_arn
}

module "app" {
  source = "../../modules/app-deploy"

  name       = local.name
  ssm_prefix = module.secrets.parameter_prefix
  # Every other environment in envs/ (a folder with a terraform.tfvars): preflight proves this host can read none of
  # them. A new environment is picked up here with no edit (D56).
  other_env_prefixes = [
    for f in fileset("${path.module}/..", "*/terraform.tfvars") : "/bos-${dirname(f)}" if dirname(f) != local.environment
  ]
  region             = var.region
  expect_data_volume = true
  artifacts_bucket   = module.artifacts.bucket_name
  registry           = module.registry.registry # pull the release's images, never build on the host (D63)
  repository_prefix  = module.registry.repository_prefix
  images             = module.registry.images
}

module "ops_access" {
  source = "../../modules/ops-access"
  count  = var.github_repository == null ? 0 : 1

  name                     = local.name
  github_repository        = var.github_repository
  github_environment       = "${local.name}-ops"
  oidc_provider_arn        = var.github_oidc_provider_arn
  instance_arn             = module.compute.instance_arn
  permissions_boundary_arn = var.permissions_boundary_arn
}
