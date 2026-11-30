output "service_url" {
  description = "Cloud Run URL of the app."
  value       = module.service.url
}

output "registry_url" {
  description = "Where CI pushes the app's images."
  value       = module.registry.repository_url
}

output "runtime_service_account" {
  description = "Service account the app runs as."
  value       = module.runtime_sa.email
}

output "database_connection_name" {
  description = "Cloud SQL connection name, or null without Postgres."
  value       = try(module.postgres[0].connection_name, null)
}

output "bucket_name" {
  description = "App bucket, or null without one."
  value       = try(module.bucket[0].name, null)
}
