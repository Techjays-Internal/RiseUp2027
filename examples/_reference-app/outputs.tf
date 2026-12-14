output "url" {
  description = "Public URL of the web service."
  value       = "${var.certificate_arn == null ? "http" : "https"}://${module.alb.dns_name}"
}

output "cluster_name" {
  description = "ECS cluster name."
  value       = module.ecs_cluster.name
}

output "service_name" {
  description = "ECS service name."
  value       = module.web.service_name
}

output "db_address" {
  description = "Database host name (private)."
  value       = module.db.address
}

output "database_url_secret_arn" {
  description = "Secrets Manager ARN holding the database URL."
  value       = module.secrets.arns["db-url"]
}

output "vpc_id" {
  description = "VPC ID."
  value       = module.network.vpc_id
}
