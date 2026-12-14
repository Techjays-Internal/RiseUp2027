output "service_url" {
  description = "Cloud Run URL of the app."
  value       = module.app.service_url
}

output "registry_url" {
  description = "Where CI pushes the app's images."
  value       = module.app.registry_url
}

output "runtime_service_account" {
  description = "Service account the app runs as."
  value       = module.app.runtime_service_account
}

output "hand_filled_secrets" {
  description = "Secret IDs a person must fill before deploy; deploy.sh checks each has a value."
  value       = sort(values(try(local.profile.secret_env, {})))
}
