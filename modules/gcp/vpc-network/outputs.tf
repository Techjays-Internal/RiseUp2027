output "network_id" {
  description = "Network ID."
  value       = google_compute_network.this.id
}

output "network_name" {
  description = "Network name."
  value       = google_compute_network.this.name
}

output "network_self_link" {
  description = "Network self link (for Cloud SQL private_network)."
  value       = google_compute_network.this.self_link
}

output "subnet_id" {
  description = "Private subnet ID."
  value       = google_compute_subnetwork.private.id
}

output "subnet_name" {
  description = "Private subnet name."
  value       = google_compute_subnetwork.private.name
}

output "private_service_access" {
  description = "Whether private services access (Service Networking peering) is configured."
  value       = var.private_service_access
}
