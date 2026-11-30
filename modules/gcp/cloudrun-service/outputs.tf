output "uri" {
  description = "Service URL."
  value       = google_cloud_run_v2_service.this.uri
}

output "name" {
  description = "Service name."
  value       = google_cloud_run_v2_service.this.name
}

output "service_account_email" {
  description = "Service account the service runs as."
  value       = google_service_account.this.email
}
