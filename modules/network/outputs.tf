output "network_id" {
  description = "Self-link ID of the VPC network."
  value       = google_compute_network.this.id
}

output "network_name" {
  description = "Name of the VPC network."
  value       = google_compute_network.this.name
}

output "subnet_id" {
  description = "Self-link ID of the regional subnet."
  value       = google_compute_subnetwork.this.id
}

output "psa_connection" {
  description = "Private services access connection, for depends_on in Cloud SQL. Null when disabled."
  value       = try(google_service_networking_connection.psa[0].id, null)
}
