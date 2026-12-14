# BOS staging: shaped like production (bos-v1.5 docs/AWS-ACCESS.md).
# One t4g.medium host, SSM only, 80/443 only, its own settings prefix, always on,
# daily and 4-hourly snapshots, termination protection, detailed monitoring, a $50 budget.
# Synthetic data and the fake model only (BOOTCAMP.md).

locals {
  name   = "bos-staging"
  prefix = "/bos-staging"
}

module "network" {
  source            = "../../../modules/aws-network"
  name              = local.name
  cidr              = "10.41.0.0/16"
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
  source                 = "../../../modules/aws-compose-host"
  name                   = local.name
  bos_env                = "prod"
  ssm_prefix             = module.secrets.prefix
  vpc_id                 = module.network.vpc_id
  subnet_id              = module.network.public_subnet_id
  instance_type          = "t4g.medium"
  root_volume_gb         = 30
  swap_gb                = 4
  artifact_bucket_arn    = var.artifact_bucket == "" ? null : "arn:aws:s3:::${var.artifact_bucket}"
  ingress_cidrs          = var.ingress_cidrs
  termination_protection = var.termination_protection
  detailed_monitoring    = true
  evidence_upload        = true # incident bundles for the Week 3 triage agent (agentops/)
}

module "snapshots" {
  source           = "../../../modules/aws-ebs-snapshots"
  name             = local.name
  target_tag       = module.host.snapshot_tag
  daily_keep       = 7
  four_hourly_keep = 12
}

module "alarms" {
  source              = "../../../modules/aws-host-alarms"
  name                = local.name
  instance_id         = module.host.instance_id
  alert_emails        = var.alert_emails
  stopped_on_schedule = false
}

module "budget" {
  source         = "../../../modules/aws-budget"
  name           = local.name
  monthly_usd    = 50
  tag_value      = "staging"
  emails         = var.alert_emails
  sns_topic_arns = [module.alarms.topic_arn]
}

module "deploy_role" {
  source         = "../../../modules/aws-github-deploy-role"
  count          = var.github_subject == "" ? 0 : 1
  name           = local.name
  github_subject = var.github_subject
  instance_arn   = module.host.instance_arn
  # Human correction (2026-12-02): the agent copied allow_start = true from dev. Staging is
  # always on, so its deploy role never needs to start the host. See evidence/reviews/.
  allow_start = false
}
