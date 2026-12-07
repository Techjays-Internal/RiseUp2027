# Cloud Run v2 service: dedicated service account, internal ingress by default, secrets from
# Secret Manager, CMEK, optional direct VPC egress.
locals {
  sa_id = substr(replace("${var.name}-run", "_", "-"), 0, 30)
}

resource "google_service_account" "this" {
  account_id   = local.sa_id
  project      = var.project
  display_name = "Cloud Run service ${var.name}"
}

# The service account may read only the secrets this service uses.
resource "google_secret_manager_secret_iam_member" "access" {
  for_each  = toset(distinct(values(var.secrets)))
  project   = var.project
  secret_id = each.value
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.this.email}"
}

resource "google_cloud_run_v2_service" "this" {
  name                = var.name
  project             = var.project
  location            = local.region
  ingress             = var.ingress
  deletion_protection = var.deletion_protection
  labels              = var.labels

  template {
    service_account                  = google_service_account.this.email
    encryption_key                   = var.kms_key_name
    max_instance_request_concurrency = var.concurrency

    scaling {
      min_instance_count = var.min_instances
      max_instance_count = var.max_instances
    }

    dynamic "vpc_access" {
      for_each = var.subnet == null ? [] : [var.subnet]
      content {
        egress = "PRIVATE_RANGES_ONLY"
        network_interfaces {
          network    = var.network
          subnetwork = vpc_access.value
        }
      }
    }

    containers {
      image = var.image
      args  = length(var.args) > 0 ? var.args : null

      ports {
        container_port = var.port
      }

      resources {
        limits = {
          cpu    = var.cpu
          memory = var.memory
        }
      }

      dynamic "env" {
        for_each = var.environment
        content {
          name  = env.key
          value = env.value
        }
      }

      dynamic "env" {
        for_each = var.secrets
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value
              version = "latest"
            }
          }
        }
      }

      dynamic "liveness_probe" {
        for_each = var.health_path == null ? [] : [var.health_path]
        content {
          http_get {
            path = liveness_probe.value
          }
        }
      }
    }
  }

  depends_on = [google_secret_manager_secret_iam_member.access]
}

# Public access is opt-in.
resource "google_cloud_run_v2_service_iam_member" "public" {
  count    = var.allow_unauthenticated ? 1 : 0
  project  = var.project
  location = google_cloud_run_v2_service.this.location
  name     = google_cloud_run_v2_service.this.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}
