# One Cloud Run service: the model gateway (ingress) and one llama.cpp server per model as
# sidecars. Sidecars share the instance's network, so the gateway reaches each model on
# 127.0.0.1:<port>; only the gateway's port is reachable from outside. Model files come read-only from a Cloud Storage bucket (gcsfuse volume).
# Scales to zero when idle; callers need roles/run.invoker AND a gateway key.

locals {
  ports = { for i, m in keys(var.models) : m => 8081 + i }
}

resource "google_cloud_run_v2_service" "this" {
  project             = var.project_id
  name                = var.name
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL" # reachable, but only with IAM (no allUsers binding)
  deletion_protection = false
  labels              = var.labels

  template {
    service_account                  = var.service_account_email
    execution_environment            = "EXECUTION_ENVIRONMENT_GEN2" # needed for the bucket volume
    timeout                          = "120s"
    max_instance_request_concurrency = 16

    scaling {
      min_instance_count = var.min_instances
      max_instance_count = var.max_instances
    }

    volumes {
      name = "models"
      gcs {
        bucket    = var.model_bucket
        read_only = true
      }
    }

    containers {
      name       = "gateway"
      image      = var.gateway_image
      depends_on = keys(var.models)

      ports {
        container_port = 8080
      }

      resources {
        limits   = { cpu = "1", memory = "1Gi" }
        cpu_idle = true
      }

      env {
        name  = "GATEWAY_KEYS"
        value = var.gateway_key_hashes # SHA-256 hashes only, never a key
      }
      env {
        name  = "GATEWAY_ENV"
        value = var.name
      }
      dynamic "env" {
        for_each = local.ports
        content {
          name  = "UPSTREAM_${upper(replace(env.key, "-", "_"))}"
          value = "http://127.0.0.1:${env.value}/v1"
        }
      }

      startup_probe {
        http_get {
          path = "/health"
          port = 8080
        }
        period_seconds    = 5
        failure_threshold = 12
      }
    }

    dynamic "containers" {
      for_each = var.models
      content {
        name    = containers.key
        image   = var.llama_image
        command = ["/app/llama-server"]
        args = [
          "-m", "/models/${containers.value.file}", "--alias", containers.value.alias,
          # 0.0.0.0: Cloud Run's startup probes come in on the container's address, not loopback.
          # Still private: only the gateway's port (8080) receives traffic from outside the instance.
          "--host", "0.0.0.0", "--port", tostring(local.ports[containers.key]),
          "--parallel", "4", "--ctx-size", "4096", "--threads", tostring(containers.value.cpu),
          "--jinja", "--metrics", "--no-webui", "--load-mode", "none", # read the file once into memory: gcsfuse is slow for mmap
        ]

        resources {
          limits   = { cpu = tostring(containers.value.cpu), memory = containers.value.memory }
          cpu_idle = true
        }

        volume_mounts {
          name       = "models"
          mount_path = "/models"
        }

        startup_probe {
          http_get {
            path = "/health"
            port = local.ports[containers.key]
          }
          initial_delay_seconds = 10
          period_seconds        = 10
          failure_threshold     = 30 # up to 5 minutes: a cold instance reads 1 GB from the bucket
          timeout_seconds       = 5
        }
      }
    }
  }
}

resource "google_cloud_run_v2_service_iam_member" "invokers" {
  for_each = toset(var.invokers)
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.this.name
  role     = "roles/run.invoker"
  member   = each.value
}
