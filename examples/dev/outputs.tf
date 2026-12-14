output "url" {
  description = "Public URL of the web service."
  value       = module.app.url
}

output "cluster_name" {
  description = "ECS cluster name."
  value       = module.app.cluster_name
}

output "service_name" {
  description = "ECS service name."
  value       = module.app.service_name
}

output "db_address" {
  description = "Database host name (private)."
  value       = module.app.db_address
}

output "database_url_secret_arn" {
  description = "Secrets Manager ARN holding the database URL."
  value       = module.app.database_url_secret_arn
}
