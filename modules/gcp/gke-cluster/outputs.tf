output "cluster_name" {
  description = "Cluster name."
  value       = google_container_cluster.this.name
}

output "endpoint" {
  description = "Control-plane endpoint (host or host:port)."
  value       = google_container_cluster.this.endpoint
}

output "ca_certificate" {
  description = "Base64-encoded cluster CA certificate."
  value       = google_container_cluster.this.master_auth[0].cluster_ca_certificate
  sensitive   = true
}

output "location" {
  description = "Cluster location."
  value       = google_container_cluster.this.location
}

locals {
  host = startswith(google_container_cluster.this.endpoint, "http") ? google_container_cluster.this.endpoint : "https://${google_container_cluster.this.endpoint}"
}

output "kubernetes" {
  description = "Connection settings for the kubernetes provider: map to local.kubernetes in the root module."
  value = {
    host                   = local.host
    cluster_ca_certificate = base64decode(google_container_cluster.this.master_auth[0].cluster_ca_certificate)
    token                  = data.google_client_config.current.access_token
  }
  sensitive  = true
  depends_on = [terraform_data.preload_images]
}

output "kubeconfig" {
  description = "kubeconfig for kubectl and infra-pilot health checks (bearer token from the Google credentials)."
  value = yamlencode({
    apiVersion        = "v1"
    kind              = "Config"
    clusters          = [{ name = var.name, cluster = { server = local.host, "certificate-authority-data" = google_container_cluster.this.master_auth[0].cluster_ca_certificate } }]
    users             = [{ name = "infra-pilot", user = { token = data.google_client_config.current.access_token } }]
    contexts          = [{ name = var.name, context = { cluster = var.name, user = "infra-pilot" } }]
    "current-context" = var.name
  })
  sensitive  = true
  depends_on = [terraform_data.preload_images]
}
