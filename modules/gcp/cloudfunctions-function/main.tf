# Cloud Functions (2nd gen): source from GCS, dedicated service account, internal-only ingress,
# secrets from Secret Manager, CMEK.
resource "google_service_account" "this" {
  account_id   = substr(replace("${var.name}-fn", "_", "-"), 0, 30)
  project      = var.project
  display_name = "Cloud Function ${var.name}"
}

resource "google_cloudfunctions2_function" "this" {
  name         = var.name
  project      = var.project
  location     = local.region
  kms_key_name = var.kms_key_name
  labels       = var.labels

  build_config {
    runtime     = var.runtime
    entry_point = var.entry_point
    source {
      storage_source {
        bucket = var.source_bucket
        object = var.source_object
      }
    }
  }

  service_config {
    available_memory               = var.memory
    timeout_seconds                = var.timeout_seconds
    max_instance_count             = var.max_instances
    ingress_settings               = var.ingress
    all_traffic_on_latest_revision = true
    service_account_email          = google_service_account.this.email
    environment_variables          = var.environment

    dynamic "secret_environment_variables" {
      for_each = var.secrets
      content {
        key        = secret_environment_variables.key
        project_id = var.project
        secret     = secret_environment_variables.value
        version    = "latest"
      }
    }
  }
}
