output "address" { value = aws_elasticache_replication_group.this.primary_endpoint_address }
output "port" { value = aws_elasticache_replication_group.this.port }
output "connection_url" {
  description = "Redis URL including the AUTH token when TLS is on. Store it with module secrets."
  value       = var.transit_encryption ? "rediss://:${random_password.auth[0].result}@${aws_elasticache_replication_group.this.primary_endpoint_address}:6379" : "redis://${aws_elasticache_replication_group.this.primary_endpoint_address}:6379"
  sensitive   = true
}
