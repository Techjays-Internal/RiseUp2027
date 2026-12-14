provider "google" {
  project = var.secrets_project
}

provider "vercel" {
  team = var.vercel_team_id
}

provider "supabase" {}

data "google_secret_manager_secret_version" "supabase_jwt_secret" {
  project = var.secrets_project
  secret  = "irona-dev-supabase-jwt-secret"
}

data "google_secret_manager_secret_version" "anthropic_api_key" {
  project = var.secrets_project
  secret  = "irona-dev-anthropic-api-key"
}

data "google_secret_manager_secret_version" "openai_api_key" {
  project = var.secrets_project
  secret  = "irona-dev-openai-api-key"
}

data "google_secret_manager_secret_version" "pipedream_client_id" {
  project = var.secrets_project
  secret  = "irona-dev-pipedream-client-id"
}

data "google_secret_manager_secret_version" "pipedream_client_secret" {
  project = var.secrets_project
  secret  = "irona-dev-pipedream-client-secret"
}

data "google_secret_manager_secret_version" "trigger_secret_key" {
  project = var.secrets_project
  secret  = "irona-dev-trigger-secret-key"
}

data "google_secret_manager_secret_version" "gchat_sa_key" {
  project = var.secrets_project
  secret  = "irona-dev-gchat-sa-key"
}

data "google_secret_manager_secret_version" "bos_service_key" {
  project = var.secrets_project
  secret  = "irona-dev-bos-service-key"
}

data "google_secret_manager_secret_version" "data_kek" {
  project = var.secrets_project
  secret  = "irona-dev-data-kek"
}

data "google_secret_manager_secret_version" "loopmessage_auth_key" {
  project = var.secrets_project
  secret  = "irona-dev-loopmessage-auth-key"
}

data "google_secret_manager_secret_version" "loopmessage_secret_key" {
  project = var.secrets_project
  secret  = "irona-dev-loopmessage-secret-key"
}

data "google_secret_manager_secret_version" "loopmessage_webhook_secret" {
  project = var.secrets_project
  secret  = "irona-dev-loopmessage-webhook-secret"
}

data "google_secret_manager_secret_version" "typesafe_api_key" {
  project = var.secrets_project
  secret  = "irona-dev-typesafe-api-key"
}

module "supabase" {
  source = "../../../modules/supabase-project"

  name            = "irona-dev"
  organization_id = var.supabase_organization_id
  region          = "ap-southeast-2"
  site_url        = "https://irona-dev.vercel.app"
}

module "vercel" {
  source = "../../../modules/vercel-nextjs-project"

  name             = "irona-dev"
  team_id          = var.vercel_team_id
  function_regions = ["syd1"]
  node_version     = "22.x"
  install_command  = "pnpm install --frozen-lockfile"

  env = {
    NEXT_PUBLIC_SUPABASE_URL = module.supabase.url
    PIPEDREAM_PROJECT_ID     = "proj_pipedream"
    GCHAT_PROJECT_NUMBER     = "123456789"
    GCHAT_SA_EMAIL           = "sa@example.com"
    BOS_URL                  = "https://bos.example.com"
    BOS_HOURLY_CAP           = "120"
    LOOPMESSAGE_SENDER       = "sandbox.loopmessage.com"
    MCP_ALLOWED_EMAILS       = "[redacted-colleague-email]"
    STEP_APPROVE             = "1"
    JEV_ENABLED              = "0"
  }

  secret_env = {
    NEXT_PUBLIC_SUPABASE_ANON_KEY = module.supabase.anon_key
    SUPABASE_SERVICE_ROLE_KEY     = module.supabase.service_role_key
    SUPABASE_JWT_SECRET           = data.google_secret_manager_secret_version.supabase_jwt_secret.secret_data
    ANTHROPIC_API_KEY             = data.google_secret_manager_secret_version.anthropic_api_key.secret_data
    OPENAI_API_KEY                = data.google_secret_manager_secret_version.openai_api_key.secret_data
    PIPEDREAM_CLIENT_ID           = data.google_secret_manager_secret_version.pipedream_client_id.secret_data
    PIPEDREAM_CLIENT_SECRET       = data.google_secret_manager_secret_version.pipedream_client_secret.secret_data
    TRIGGER_SECRET_KEY            = data.google_secret_manager_secret_version.trigger_secret_key.secret_data
    GCHAT_SA_KEY                  = data.google_secret_manager_secret_version.gchat_sa_key.secret_data
    BOS_SERVICE_KEY               = data.google_secret_manager_secret_version.bos_service_key.secret_data
    DATA_KEK                      = data.google_secret_manager_secret_version.data_kek.secret_data
    LOOPMESSAGE_AUTH_KEY          = data.google_secret_manager_secret_version.loopmessage_auth_key.secret_data
    LOOPMESSAGE_SECRET_KEY        = data.google_secret_manager_secret_version.loopmessage_secret_key.secret_data
    LOOPMESSAGE_WEBHOOK_SECRET    = data.google_secret_manager_secret_version.loopmessage_webhook_secret.secret_data
    TYPESAFE_API_KEY              = data.google_secret_manager_secret_version.typesafe_api_key.secret_data
  }
}
