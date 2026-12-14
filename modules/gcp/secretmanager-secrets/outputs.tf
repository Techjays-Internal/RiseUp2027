output "ids" {
  description = "Secret key => secret resource ID (projects/<p>/secrets/<id>)."
  value       = { for k, s in google_secret_manager_secret.this : k => s.id }
}

output "secret_ids" {
  description = "Secret key => short secret ID, for Cloud Run secret environment references."
  value       = { for k, s in google_secret_manager_secret.this : k => s.secret_id }
}

output "generated_values" {
  description = "Generated secret values, for composing connection strings."
  value       = { for k, v in random_password.generated : k => v.result }
  sensitive   = true
}
