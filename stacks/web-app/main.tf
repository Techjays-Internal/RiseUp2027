locals {
  prefix = "${var.app}-${var.env}"

  common_labels = merge(var.labels, {
    app        = var.app
    env        = var.env
    managed-by = "terraform"
  })

  runtime_roles = concat(
    ["roles/logging.logWriter", "roles/monitoring.metricWriter", "roles/cloudtrace.agent"],
    var.postgres.enabled ? ["roles/cloudsql.client"] : [],
  )

  db_env = var.postgres.enabled ? {
    DB_HOST = module.postgres[0].private_ip
    DB_PORT = "5432"
    DB_NAME = module.postgres[0].database_name
    DB_USER = module.postgres[0].user_name
  } : {}

  bucket_env = var.bucket.enabled ? { GCS_BUCKET = module.bucket[0].name } : {}

  db_secret_env = var.postgres.enabled ? { DB_PASSWORD = module.postgres[0].password_secret_id } : {}
}

module "network" {
  source = "../../modules/network"

  project_id                     = var.project_id
  name                           = "${local.prefix}-vpc"
  region                         = var.region
  subnet_cidr                    = var.subnet_cidr
  enable_private_services_access = var.postgres.enabled
  enable_nat                     = var.enable_nat
}

module "runtime_sa" {
  source = "../../modules/service-account"

  project_id    = var.project_id
  account_id    = "${local.prefix}-run"
  display_name  = "${var.app} ${var.env} Cloud Run runtime"
  project_roles = local.runtime_roles
}

module "registry" {
  source = "../../modules/artifact-registry"

  project_id     = var.project_id
  region         = var.region
  name           = local.prefix
  reader_members = [module.runtime_sa.member]
  labels         = local.common_labels
}

module "bucket" {
  source = "../../modules/gcs-bucket"
  count  = var.bucket.enabled ? 1 : 0

  project_id    = var.project_id
  name          = "${var.project_id}-${local.prefix}-files"
  location      = var.region
  force_destroy = var.throwaway
  labels        = local.common_labels
  iam = [{
    role   = "roles/storage.objectAdmin"
    member = module.runtime_sa.member
  }]
}

module "postgres" {
  source = "../../modules/cloudsql-postgres"
  count  = var.postgres.enabled ? 1 : 0

  project_id          = var.project_id
  name                = "${local.prefix}-pg"
  region              = var.region
  network_id          = module.network.network_id
  tier                = var.postgres.tier
  high_availability   = var.postgres.high_availability
  deletion_protection = !var.throwaway
  database_name       = var.postgres.database_name
  user_name           = var.postgres.user_name
  labels              = local.common_labels

  depends_on = [module.network]
}

# Secrets the app needs that a person fills in by hand (API keys and the like).
# Terraform only reads them and grants access; the values never enter state.
data "google_secret_manager_secret" "external" {
  for_each  = var.secret_env
  project   = var.project_id
  secret_id = each.value
}

resource "google_secret_manager_secret_iam_member" "external" {
  for_each  = data.google_secret_manager_secret.external
  project   = var.project_id
  secret_id = each.value.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = module.runtime_sa.member
}

resource "google_secret_manager_secret_iam_member" "db_password" {
  count     = var.postgres.enabled ? 1 : 0
  project   = var.project_id
  secret_id = module.postgres[0].password_secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = module.runtime_sa.member
}

module "service" {
  source = "../../modules/cloud-run-service"

  project_id            = var.project_id
  name                  = local.prefix
  region                = var.region
  image                 = var.service.image
  port                  = var.service.port
  cpu                   = var.service.cpu
  memory                = var.service.memory
  min_instances         = var.service.min_instances
  max_instances         = var.service.max_instances
  health_check_path     = var.service.health_check_path
  allow_unauthenticated = var.service.public
  service_account_email = module.runtime_sa.email
  subnet_id             = var.postgres.enabled ? module.network.subnet_id : null
  deletion_protection   = !var.throwaway
  labels                = local.common_labels

  env        = merge(var.env_vars, local.db_env, local.bucket_env)
  secret_env = merge(var.secret_env, local.db_secret_env)

  depends_on = [
    google_secret_manager_secret_iam_member.external,
    google_secret_manager_secret_iam_member.db_password,
  ]
}
