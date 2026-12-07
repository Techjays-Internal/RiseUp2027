output "name" {
  description = "Function name."
  value       = google_cloudfunctions2_function.this.name
}

output "url" {
  description = "Function URL."
  value       = google_cloudfunctions2_function.this.url
}

output "service_account_email" {
  description = "Service account the function runs as."
  value       = google_service_account.this.email
}
