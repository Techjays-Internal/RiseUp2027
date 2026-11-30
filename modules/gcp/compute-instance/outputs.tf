output "name" {
  description = "Instance name."
  value       = google_compute_instance.this.name
}

output "internal_ip" {
  description = "Internal IP address."
  value       = google_compute_instance.this.network_interface[0].network_ip
}

output "service_account_email" {
  description = "Service account the VM runs as."
  value       = google_service_account.this.email
}
