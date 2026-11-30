provider "google" {
  project = var.secrets_project
}

provider "vercel" {
  team = var.vercel_team_id
}

provider "supabase" {}

data "google_secret_manager_secret_version" "anthropic_api_key" {
  project = var.secrets_project
  secret  = "irona-dev-anthropic-api-key"
}

data "google_secret_manager_secret_version" "bos_service_key" {
  project = var.secrets_project
  secret  = "irona-dev-bos-service-key"
}

data "google_secret_manager_secret_version" "data_kek" {
  project = var.secrets_project
  secret  = "irona-dev-data-kek"
}

data "google_secret_manager_secret_version" "gchat_sa_key" {
  project = var.secrets_project
  secret  = "irona-dev-gchat-sa-key"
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

data "google_secret_manager_secret_version" "openai_api_key" {
  project = var.secrets_project
  secret  = "irona-dev-openai-api-key"
}

data "google_secret_manager_secret_version" "pipedream_client_secret" {
  project = var.secrets_project
  secret  = "irona-dev-pipedream-client-secret"
}

data "google_secret_manager_secret_version" "supabase_jwt_secret" {
  project = var.secrets_project
  secret  = "irona-dev-supabase-jwt-secret"
}

data "google_secret_manager_secret_version" "trigger_secret_key" {
  project = var.secrets_project
  secret  = "irona-dev-trigger-secret-key"
}

data "google_secret_manager_secret_version" "typesafe_api_key" {
  project = var.secrets_project
  secret  = "irona-dev-typesafe-api-key"
}

data "google_secret_manager_secret_version" "google_client_id" {
  project = var.secrets_project
  secret  = "irona-dev-google-client-id"
}

data "google_secret_manager_secret_version" "google_secret" {
  project = var.secrets_project
  secret  = "irona-dev-google-secret"
}

data "google_secret_manager_secret_version" "azure_client_id" {
  project = var.secrets_project
  secret  = "irona-dev-azure-client-id"
}

data "google_secret_manager_secret_version" "azure_secret" {
  project = var.secrets_project
  secret  = "irona-dev-azure-secret"
}

data "google_secret_manager_secret_version" "app_url" {
  project = var.secrets_project
  secret  = "irona-dev-app-url"
}

data "google_secret_manager_secret_version" "bos_hourly_cap" {
  project = var.secrets_project
  secret  = "irona-dev-bos-hourly-cap"
}

data "google_secret_manager_secret_version" "bos_url" {
  project = var.secrets_project
  secret  = "irona-dev-bos-url"
}

data "google_secret_manager_secret_version" "gchat_project_number" {
  project = var.secrets_project
  secret  = "irona-dev-gchat-project-number"
}

data "google_secret_manager_secret_version" "gchat_sa_email" {
  project = var.secrets_project
  secret  = "irona-dev-gchat-sa-email"
}

data "google_secret_manager_secret_version" "jev_enabled" {
  project = var.secrets_project
  secret  = "irona-dev-jev-enabled"
}

data "google_secret_manager_secret_version" "loopmessage_sender" {
  project = var.secrets_project
  secret  = "irona-dev-loopmessage-sender"
}

data "google_secret_manager_secret_version" "mcp_allowed_emails" {
  project = var.secrets_project
  secret  = "irona-dev-mcp-allowed-emails"
}

data "google_secret_manager_secret_version" "pipedream_client_id" {
  project = var.secrets_project
  secret  = "irona-dev-pipedream-client-id"
}

data "google_secret_manager_secret_version" "pipedream_environment" {
  project = var.secrets_project
  secret  = "irona-dev-pipedream-environment"
}

data "google_secret_manager_secret_version" "pipedream_project_id" {
  project = var.secrets_project
  secret  = "irona-dev-pipedream-project-id"
}

data "google_secret_manager_secret_version" "portfolio_preview_file" {
  project = var.secrets_project
  secret  = "irona-dev-portfolio-preview-file"
}

data "google_secret_manager_secret_version" "step_approve" {
  project = var.secrets_project
  secret  = "irona-dev-step-approve"
}

module "supabase" {
  source = "../../../modules/supabase-project"

  name                 = "irona-dev"
  organization_id      = var.supabase_organization_id
  region               = "ap-southeast-2"
  instance_size        = "micro"
  site_url             = data.google_secret_manager_secret_version.app_url.secret_data
  disable_email_signup = true

  google_oauth = {
    client_id = data.google_secret_manager_secret_version.google_client_id.secret_data
    secret    = data.google_secret_manager_secret_version.google_secret.secret_data
  }

  azure_oauth = {
    client_id = data.google_secret_manager_secret_version.azure_client_id.secret_data
    secret    = data.google_secret_manager_secret_version.azure_secret.secret_data
  }
}

module "vercel" {
  source = "../../../modules/vercel-nextjs-project"

  name             = "irona-dev"
  team_id          = var.vercel_team_id
  node_version     = "22.x"
  install_command  = "pnpm install --frozen-lockfile"
  function_regions = ["syd1"]

  env = {
    APP_URL                  = data.google_secret_manager_secret_version.app_url.secret_data
    BOS_HOURLY_CAP           = data.google_secret_manager_secret_version.bos_hourly_cap.secret_data
    BOS_URL                  = data.google_secret_manager_secret_version.bos_url.secret_data
    GCHAT_PROJECT_NUMBER     = data.google_secret_manager_secret_version.gchat_project_number.secret_data
    GCHAT_SA_EMAIL           = data.google_secret_manager_secret_version.gchat_sa_email.secret_data
    JEV_ENABLED              = data.google_secret_manager_secret_version.jev_enabled.secret_data
    LOOPMESSAGE_SENDER       = data.google_secret_manager_secret_version.loopmessage_sender.secret_data
    MCP_ALLOWED_EMAILS       = data.google_secret_manager_secret_version.mcp_allowed_emails.secret_data
    NEXT_PUBLIC_APP_URL      = data.google_secret_manager_secret_version.app_url.secret_data
    NEXT_PUBLIC_SUPABASE_URL = module.supabase.url
    PIPEDREAM_CLIENT_ID      = data.google_secret_manager_secret_version.pipedream_client_id.secret_data
    PIPEDREAM_ENVIRONMENT    = data.google_secret_manager_secret_version.pipedream_environment.secret_data
    PIPEDREAM_PROJECT_ID     = data.google_secret_manager_secret_version.pipedream_project_id.secret_data
    PORTFOLIO_PREVIEW_FILE   = data.google_secret_manager_secret_version.portfolio_preview_file.secret_data
    STEP_APPROVE             = data.google_secret_manager_secret_version.step_approve.secret_data
  }

  secret_env = {
    ANTHROPIC_API_KEY             = data.google_secret_manager_secret_version.anthropic_api_key.secret_data
    BOS_SERVICE_KEY               = data.google_secret_manager_secret_version.bos_service_key.secret_data
    DATA_KEK                      = data.google_secret_manager_secret_version.data_kek.secret_data
    GCHAT_SA_KEY                  = data.google_secret_manager_secret_version.gchat_sa_key.secret_data
    LOOPMESSAGE_AUTH_KEY          = data.google_secret_manager_secret_version.loopmessage_auth_key.secret_data
    LOOPMESSAGE_SECRET_KEY        = data.google_secret_manager_secret_version.loopmessage_secret_key.secret_data
    LOOPMESSAGE_WEBHOOK_SECRET    = data.google_secret_manager_secret_version.loopmessage_webhook_secret.secret_data
    NEXT_PUBLIC_SUPABASE_ANON_KEY = module.supabase.anon_key
    OPENAI_API_KEY                = data.google_secret_manager_secret_version.openai_api_key.secret_data
    PIPEDREAM_CLIENT_SECRET       = data.google_secret_manager_secret_version.pipedream_client_secret.secret_data
    SUPABASE_JWT_SECRET           = data.google_secret_manager_secret_version.supabase_jwt_secret.secret_data
    SUPABASE_SERVICE_ROLE_KEY     = module.supabase.service_role_key
    TRIGGER_SECRET_KEY            = data.google_secret_manager_secret_version.trigger_secret_key.secret_data
    TYPESAFE_API_KEY              = data.google_secret_manager_secret_version.typesafe_api_key.secret_data
  }
}
