# Private, VPC-native GKE cluster: private nodes, Workload Identity, shielded nodes,
# Dataplane V2 network policy, CMEK for Kubernetes secrets, release channel, managed node pool,
# Binary Authorization and intranode visibility.
data "google_client_config" "current" {}

locals {
  project = coalesce(var.project, data.google_client_config.current.project)
}

resource "google_service_account" "nodes" {
  account_id   = substr(replace("${var.name}-nodes", "_", "-"), 0, 30)
  project      = var.project
  display_name = "GKE nodes ${var.name}"
}

resource "google_container_cluster" "this" {
  name                     = var.name
  project                  = var.project
  location                 = local.location
  network                  = var.network
  subnetwork               = var.subnet
  remove_default_node_pool = true
  initial_node_count       = 1
  enable_shielded_nodes    = true
  datapath_provider        = "ADVANCED_DATAPATH"
  deletion_protection      = var.deletion_protection
  resource_labels          = merge({ managed-by = "infra-pilot" }, var.labels)
  # Flow logs for pod-to-pod traffic on the same node (otherwise invisible to VPC flow logs).
  enable_intranode_visibility = var.intranode_visibility

  release_channel {
    channel = var.release_channel
  }

  ip_allocation_policy {}

  private_cluster_config {
    enable_private_nodes    = true
    enable_private_endpoint = var.private_endpoint
    master_ipv4_cidr_block  = var.master_cidr
  }

  master_authorized_networks_config {
    dynamic "cidr_blocks" {
      for_each = var.authorized_networks
      content {
        cidr_block   = cidr_blocks.value
        display_name = cidr_blocks.value
      }
    }
  }

  master_auth {
    client_certificate_config {
      issue_client_certificate = false
    }
  }

  workload_identity_config {
    workload_pool = "${local.project}.svc.id.goog"
  }

  # Binary Authorization: enforce the project's singleton policy (the default policy allows every
  # image, so this changes nothing until the project defines one). Needs the Binary Authorization
  # API enabled in the project; set binary_authorization = "DISABLED" where it is not.
  binary_authorization {
    evaluation_mode = var.binary_authorization
  }

  database_encryption {
    state    = var.kms_key_name == null ? "DECRYPTED" : "ENCRYPTED"
    key_name = var.kms_key_name
  }
}

resource "google_container_node_pool" "this" {
  name               = "${var.name}-pool"
  project            = var.project
  location           = local.location
  cluster            = google_container_cluster.this.name
  initial_node_count = var.node_count

  management {
    auto_repair  = true
    auto_upgrade = true
  }

  node_config {
    machine_type      = var.machine_type
    image_type        = "COS_CONTAINERD"
    service_account   = google_service_account.nodes.email
    oauth_scopes      = ["https://www.googleapis.com/auth/cloud-platform"]
    boot_disk_kms_key = var.kms_key_name
    labels            = var.labels
    metadata = {
      disable-legacy-endpoints = "true"
    }

    shielded_instance_config {
      enable_secure_boot          = true
      enable_integrity_monitoring = true
    }

    workload_metadata_config {
      mode = "GKE_METADATA"
    }
  }
}

# Emulator only: load locally built images into the k3s node's containerd so pods can start
# without a registry (the GCP emulator has no Artifact Registry). Kubernetes resources wait for
# this through the `kubernetes`/`kubeconfig` outputs. Real GKE pulls from Artifact Registry instead.
resource "terraform_data" "preload_images" {
  count            = length(var.preload_images) > 0 ? 1 : 0
  triggers_replace = [google_container_node_pool.this.id, join(",", sort(var.preload_images))]

  provisioner "local-exec" {
    interpreter = ["/bin/bash", "-c"]
    environment = {
      CLUSTER = var.name
      IMAGES  = join(" ", var.preload_images)
    }
    command = file("${path.module}/preload-images.sh")
  }
}
