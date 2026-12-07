# BOS dev: shaped like today's dev server (bos-v1.5 docs/DEV-SERVER.md).
# One t4g.small host with swap, SSM only, 80/443 only, its own settings prefix, weekday
# hours, daily snapshots, a $25 budget. Synthetic data and the fake model only.

locals {
  name   = "bos-dev"
  prefix = "/bos-dev"
}

module "network" {
  source            = "../../../modules/aws-network"
  name              = local.name
  cidr              = "10.40.0.0/16"
  availability_zone = "${var.region}a"
}

# Everything env-from-ssm.py requires (REQUIRED), under this environment's own prefix.
module "secrets" {
  source = "../../../modules/aws-ssm-secrets"
  prefix = local.prefix

  # Random, like scripts/init-env.sh; write-only, never in state.
  generated = [
    "POSTGRES_PASSWORD",
    "MEMORY_DB_PASSWORD",
    "SALESOPS_DB_PASSWORD",
    "BRAIN_DB_PASSWORD",
    "BRAIN_SERVER_TOKEN",
    "CONNECTOR_TOKEN",
    "SALESOPS_SESSION_SECRET",
    "BOSM_SESSION_SECRET",
  ]

  # Filled later: the Fernet key by a person (format in env/salesops.env.example), the
  # Memory tokens by scripts/seed.sh. Google sign-in stays unset in the bootcamp (BOOTCAMP.md).
  manual = [
    "PERSON_TOKEN_ENCRYPTION_KEY",
    "GOOGLE_OAUTH_CLIENT_ID",
    "GOOGLE_OAUTH_CLIENT_SECRET",
    "MEMORY_TOKEN",
    "MEMORY_OPS_TOKEN",
  ]

  # The fake model: no model key in the bootcamp (BOOTCAMP.md, "No real mail or CRM").
  plain = {
    BRAIN_MODEL = "fake"
  }
}

module "host" {
  source              = "../../../modules/aws-compose-host"
  name                = local.name
  bos_env             = "dev"
  ssm_prefix          = module.secrets.prefix
  vpc_id              = module.network.vpc_id
  subnet_id           = module.network.public_subnet_id
  instance_type       = "t4g.small"
  root_volume_gb      = 30
  swap_gb             = 4
  artifact_bucket_arn = var.artifact_bucket == "" ? null : "arn:aws:s3:::${var.artifact_bucket}"
  ingress_cidrs       = var.ingress_cidrs
}

module "snapshots" {
  source     = "../../../modules/aws-ebs-snapshots"
  name       = local.name
  target_tag = module.host.snapshot_tag
  daily_keep = 7
}

module "alarms" {
  source              = "../../../modules/aws-host-alarms"
  name                = local.name
  instance_id         = module.host.instance_id
  alert_emails        = var.alert_emails
  stopped_on_schedule = true
}

module "schedule" {
  source       = "../../../modules/aws-instance-schedule"
  name         = local.name
  instance_id  = module.host.instance_id
  instance_arn = module.host.instance_arn
}

module "budget" {
  source         = "../../../modules/aws-budget"
  name           = local.name
  monthly_usd    = 25
  tag_value      = "dev"
  emails         = var.alert_emails
  sns_topic_arns = [module.alarms.topic_arn]
}

module "deploy_role" {
  source         = "../../../modules/aws-github-deploy-role"
  count          = var.github_subject == "" ? 0 : 1
  name           = local.name
  github_subject = var.github_subject
  instance_arn   = module.host.instance_arn
  allow_start    = true
}
