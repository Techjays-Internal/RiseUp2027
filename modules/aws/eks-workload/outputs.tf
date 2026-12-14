output "service_name" {
  description = "Kubernetes Service name (equals the workload name)."
  value       = var.name
}

output "cluster_dns" {
  description = "In-cluster DNS name of the Service, e.g. for nginx upstreams."
  value       = "${var.name}.${var.namespace}.svc.cluster.local"
}

output "kind" {
  description = "Deployment or StatefulSet."
  value       = local.kind
}
