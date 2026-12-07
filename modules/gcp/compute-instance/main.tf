# Shielded VM on Container-Optimized OS running one container (gce-container-declaration),
# OS Login only, no external IP by default, dedicated service account, CMEK boot disk.
locals {
  container_declaration = yamlencode({
    spec = {
      containers = [{
        name  = var.name
        image = var.image
        env   = [for k in sort(keys(var.environment)) : { name = k, value = var.environment[k] }]
        securityContext = {
          privileged = false
        }
      }]
      restartPolicy = "Always"
    }
  })
}

resource "google_service_account" "this" {
  account_id   = substr(replace("${var.name}-vm", "_", "-"), 0, 30)
  project      = var.project
  display_name = "VM ${var.name}"
}

resource "google_compute_instance" "this" {
  name                      = var.name
  project                   = var.project
  zone                      = local.zone
  machine_type              = var.machine_type
  can_ip_forward            = false
  allow_stopping_for_update = true
  labels                    = var.labels
  tags                      = var.network_tags

  boot_disk {
    kms_key_self_link = var.kms_key_name
    initialize_params {
      image = var.boot_image
      size  = var.disk_size_gb
      type  = "pd-balanced"
    }
  }

  network_interface {
    subnetwork = var.subnet
    dynamic "access_config" {
      for_each = var.external_ip ? [1] : []
      content {}
    }
  }

  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }

  metadata = {
    enable-oslogin            = "TRUE"
    block-project-ssh-keys    = "TRUE"
    serial-port-enable        = "FALSE"
    google-logging-enabled    = "true"
    gce-container-declaration = local.container_declaration
  }

  service_account {
    email  = google_service_account.this.email
    scopes = ["cloud-platform"]
  }
}
