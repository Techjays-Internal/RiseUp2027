output "address" { value = local.endpoint }
output "port" { value = aws_elasticache_replication_group.this.port }
output "connection_url" {
  description = "Redis URL including the AUTH token when TLS is on. Store it with module secrets."
  value       = var.transit_encryption ? "rediss://:${random_password.auth[0].result}@${local.endpoint}:6379" : "redis://${local.endpoint}:6379"
  sensitive   = true
}
