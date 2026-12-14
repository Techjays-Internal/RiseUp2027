output "connection_name" {
  description = "Instance connection name (project:region:instance)."
  value       = google_sql_database_instance.this.connection_name
}

output "private_address" {
  description = "Private IP address (empty without a private network)."
  value       = google_sql_database_instance.this.private_ip_address
}

output "address" {
  description = "Address clients use (private IP when configured, otherwise the first IP)."
  value       = var.private_network == null ? google_sql_database_instance.this.first_ip_address : google_sql_database_instance.this.private_ip_address
}

output "database" {
  description = "Database name."
  value       = google_sql_database.this.name
}

output "username" {
  description = "Application user."
  value       = google_sql_user.this.name
}

output "password_secret_id" {
  description = "Secret Manager secret ID holding the password."
  value       = google_secret_manager_secret.password.secret_id
}

output "password" {
  description = "Application user password."
  value       = random_password.this.result
  sensitive   = true
}

output "connection_url" {
  description = "Connection URL with credentials. Store it with module secretmanager-secrets; never pass as plain environment."
  value       = "${startswith(var.database_version, "POSTGRES") ? "postgresql" : "mysql"}://${google_sql_user.this.name}:${random_password.this.result}@${var.private_network == null ? google_sql_database_instance.this.first_ip_address : google_sql_database_instance.this.private_ip_address}/${google_sql_database.this.name}"
  sensitive   = true
}
