# Model serving for BOS staging (Week 2): an open model behind the gateway, inside staging's VPC.
# Its own root and state, so serving comes up and goes down without touching BOS:
#   make bos-staging-model / make bos-staging-model-down   (same plan -> review -> typed approval)
# Needs BOS staging up first (it finds staging's network and host by their Name tags).
#
# One Graviton host runs llama.cpp's llama-server twice (base and fine-tuned model) and the
# gateway, from llmops/serving/compose.yml. Only the BOS staging host may reach the gateway
# (port 8088); nothing is open to the internet. Capacity and cost reasoning: DECISIONS.md D25.

locals {
  name   = "bos-staging-model"
  prefix = "/bos-staging-model"
  bos    = "bos-staging" # the BOS environment this serves
  port   = 8088
  models = ["bos-finsent-base", "bos-finsent-ft", "gemini-3.8-flash", "gemini-3.5-flash-lite"]
}

# ---------------------------------------------------------------- BOS staging, found by tags

data "aws_vpc" "bos" {
  tags = { Name = local.bos }
}

data "aws_subnet" "bos_public" {
  vpc_id = data.aws_vpc.bos.id
  tags   = { Name = "${local.bos}-public" }
}

data "aws_security_group" "bos_host" {
  vpc_id = data.aws_vpc.bos.id
  name   = "${local.bos}-host"
}

data "aws_iam_role" "bos_host" {
  name = "${local.bos}-host"
}

# ---------------------------------------------------------------- settings

module "secrets" {
  source = "../../../modules/aws-ssm-secrets"
  prefix = local.prefix

  # Client keys for the gateway: random, write-only, never in state. The gateway only ever sees
  # their SHA-256 (llmops/serving/host-up.sh hashes them when it starts).
  generated = [
    "GATEWAY_KEY_BRAIN", # what BOS's Brain (on the staging host) sends
    "GATEWAY_KEY_BENCH", # the benchmark's own key, so its traffic is told apart
  ]

  # The hosted model's key, for the comparison routes. A person fills it (docs/CREDENTIALS.md):
  # the Gemini key of the capped GCP project, never a BOS key.
  manual = ["GEMINI_API_KEY"]

  plain = {
    GATEWAY_ENV = "staging-model"
  }
}

# ---------------------------------------------------------------- the serving host

module "host" {
  source                 = "../../../modules/aws-compose-host"
  name                   = local.name
  bos_env                = "prod"
  ssm_prefix             = module.secrets.prefix
  vpc_id                 = data.aws_vpc.bos.id
  subnet_id              = data.aws_subnet.bos_public.id
  instance_type          = var.instance_type
  root_volume_gb         = 30
  swap_gb                = 0
  artifact_bucket_arn    = var.artifact_bucket == "" ? null : "arn:aws:s3:::${var.artifact_bucket}"
  ingress_cidrs          = [] # nothing from the internet: not even 80/443
  termination_protection = false
  detailed_monitoring    = true
  evidence_upload        = true # incident bundles for the Week 3 triage agent (agentops/)
}

# Only BOS staging's host may call the gateway.
resource "aws_vpc_security_group_ingress_rule" "gateway_from_bos" {
  security_group_id            = module.host.security_group_id
  referenced_security_group_id = data.aws_security_group.bos_host.id
  ip_protocol                  = "tcp"
  from_port                    = local.port
  to_port                      = local.port
  description                  = "Model gateway, from the BOS staging host only"
}

# BOS staging's host may read the Brain's gateway key, and nothing else under this prefix.
resource "aws_iam_role_policy" "bos_reads_gateway_key" {
  name = "${local.name}-brain-key"
  role = data.aws_iam_role.bos_host.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["ssm:GetParameter"]
      Resource = "arn:aws:ssm:${var.region}:${var.aws_account_id}:parameter${local.prefix}/GATEWAY_KEY_BRAIN"
    }]
  })
}

# The benchmark runs on this host and leaves its raw results here; the laptop downloads them
# into llmops/results/raw. Write-only, and only under this host's results/ folder.
resource "aws_iam_role_policy" "results_upload" {
  count = var.artifact_bucket == "" ? 0 : 1
  name  = "${local.name}-results"
  role  = module.host.role_name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:PutObject"]
      Resource = "arn:aws:s3:::${var.artifact_bucket}/${local.name}/results/*"
    }]
  })
}

# ---------------------------------------------------------------- watch it

module "alarms" {
  source              = "../../../modules/aws-host-alarms"
  name                = local.name
  instance_id         = module.host.instance_id
  alert_emails        = var.alert_emails
  stopped_on_schedule = false
}

module "dashboard" {
  source           = "../../../modules/aws-llm-dashboard"
  name             = local.name
  region           = var.region
  environment      = "staging-model"
  models           = local.models
  instance_id      = module.host.instance_id
  p95_latency_ms   = var.p95_latency_ms
  hourly_spend_usd = 1
  alarm_topic_arn  = module.alarms.topic_arn
}

module "budget" {
  source         = "../../../modules/aws-budget"
  name           = local.name
  monthly_usd    = 30
  tag_value      = "staging-model"
  emails         = var.alert_emails
  sns_topic_arns = [module.alarms.topic_arn]
}
