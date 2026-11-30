# BOS staging: shaped like production, built from the same modules as dev; only the values differ.
#
# Environment spec
#   Name:     staging (resource prefix bos-staging, SSM prefix /bos-staging, KMS alias/bos-staging)
#   Purpose:  rehearse a production-shaped deploy in the sandbox: production-sized, always-on hosting, BOS in its
#             sandbox-safe mode (D65).
#   Region:   us-east-1 (env-from-ssm.py hard-codes it)
#   Modules:  kms, network, security, storage, secrets, compute, backup, monitoring, registry, image-build, app-deploy (+ ops-access). No scheduler.
#   Differs from dev, and why:
#     compute.instance_type     t4g.medium (4 GB)  "give v1.5 at least 4 GB"; prod-sized, so no swap
#     compute.bos_env           dev  (same)        D65: BOS's prod mode serves every real rep and turns on HubSpot and
#                                                  research features that need production credentials; dev mode
#                                                  serves the demo rep only. Own prefix and hostname, as dev.
#     storage.size_gb           40                 prod-shaped room for images, build cache and Postgres
#     storage.final_snapshot    true               teardown keeps the data as a snapshot
#     backup.enable_frequent    true               prod policy: every 4 h, keep 12, on top of daily keep 7
#     monitoring.auto_recover   true               prod: recover onto new hardware on a system status failure
#     monitoring.budget         $60 (variable)     t4g.medium + disks + monitoring + 4-hourly snapshots
#     alarm_emails              required           production-shaped means someone hears the alarms (Week 1 D29)
#     scheduler                 off                prod-shaped is always on; tear staging down when unused instead
#     network.cidr_block        10.41.0.0/16       does not overlap dev (10.40.0.0/16)
#     network.flow_log_ret.     30 days            longer than dev's 14
#   Same as dev: fake model, sandbox Compose overlay (Gmail reader/worker off), termination_protection = false
#   (sandbox teardown in one approved step), KMS deletion window 7 days.

locals {
  environment = "staging"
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
  cidr_block               = "10.41.0.0/16" # dev is 10.40.0.0/16
  availability_zones       = [var.availability_zone]
  kms_key_arn              = module.kms.key_arn
  flow_log_retention_days  = 30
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
  size_gb            = 40
  kms_key_arn        = module.kms.key_arn
  snapshot_tag_value = local.name
  final_snapshot     = true # teardown keeps the data as a snapshot (delete it by hand when done)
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
    BRAIN_MODEL = "fake" # no model key in the sandbox, even when shaped like prod
  }
}

module "compute" {
  source = "../../modules/compute"

  name                       = local.name
  bos_env                    = "dev" # D65: demo rep and synthetic data only; own prefix and hostname, never prod's
  ssm_prefix                 = module.secrets.parameter_prefix
  vpc_id                     = module.network.vpc_id
  subnet_id                  = module.network.public_subnet_ids[0]
  security_group_ids         = [module.security.security_group_id]
  attach_data_volume         = true
  data_volume_id             = module.storage.volume_id
  instance_type              = "t4g.medium" # 4 GB RAM: "give v1.5 at least 4 GB"
  swap_size_gb               = 0            # prod-sized RAM, no swap needed
  root_volume_size_gb        = 20           # OS only; Docker data is on the storage volume
  detailed_monitoring        = true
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
  enable_frequent          = true # prod: every 4 h, keep 12
  frequent_retain_count    = 12
  permissions_boundary_arn = var.permissions_boundary_arn
}

module "monitoring" {
  source = "../../modules/monitoring"

  name               = local.name
  environment        = local.environment
  instance_id        = module.compute.instance_id
  kms_key_arn        = module.kms.key_arn
  alarm_emails       = var.alarm_emails
  auto_recover       = true
  monthly_budget_usd = var.monthly_budget_usd
}

# No scheduler: production-shaped means always on. Tear staging down when it is not in use (make destroy-staging).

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
