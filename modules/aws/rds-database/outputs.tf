output "address" { value = aws_db_instance.this.address }
output "port" { value = aws_db_instance.this.port }
output "db_name" { value = aws_db_instance.this.db_name }
output "username" { value = aws_db_instance.this.username }
output "password" {
  value     = random_password.master.result
  sensitive = true
}
output "connection_url" {
  description = "Full connection URL including credentials. Store it with module secrets (var.values); never pass as plain environment."
  value       = "${local.scheme}://${aws_db_instance.this.username}:${random_password.master.result}@${aws_db_instance.this.address}:${aws_db_instance.this.port}/${aws_db_instance.this.db_name}"
  sensitive   = true
}
output "replica_addresses" {
  description = "Hostnames of the read replicas (empty without read_replica_count)."
  value       = aws_db_instance.replica[*].address
}
output "storage_autoscaling" {
  description = "Whether RDS storage autoscaling is on (max_allocated_storage set)."
  value       = var.max_allocated_storage != null
}
