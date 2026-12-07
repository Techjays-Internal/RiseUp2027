# Postgres + Auth + RLS host. Migrations are not applied here: the app's own
# `supabase/migrations` go in with `supabase db push` after the project exists.

resource "random_password" "db" {
  length  = 32
  special = false
}

resource "supabase_project" "this" {
  organization_id   = var.organization_id
  name              = var.name
  region            = var.region
  instance_size     = var.instance_size
  database_password = random_password.db.result

  lifecycle {
    # Changing the password through Terraform recreates nothing but is easy to do by
    # accident; rotate it in the dashboard instead.
    ignore_changes = [database_password]
  }
}

resource "supabase_settings" "this" {
  project_ref = supabase_project.this.id

  auth = jsonencode(merge(
    {
      site_url       = var.site_url
      uri_allow_list = join(",", var.redirect_urls)
      disable_signup = var.disable_email_signup
    },
    var.google_oauth == null ? {} : {
      external_google_enabled   = true
      external_google_client_id = var.google_oauth.client_id
      external_google_secret    = var.google_oauth.secret
    },
    var.azure_oauth == null ? {} : {
      external_azure_enabled   = true
      external_azure_client_id = var.azure_oauth.client_id
      external_azure_secret    = var.azure_oauth.secret
      external_azure_url       = var.azure_oauth.tenant_url
    },
  ))
}

data "supabase_apikeys" "this" {
  project_ref = supabase_project.this.id
}
