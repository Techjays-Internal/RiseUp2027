output "email" {
  description = "Service account email."
  value       = google_service_account.this.email
}

output "member" {
  description = "IAM member string for the service account."
  value       = "serviceAccount:${google_service_account.this.email}"
}
