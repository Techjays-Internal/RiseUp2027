output "vpc_id" { value = aws_vpc.this.id }
output "subnet_ids" { value = aws_subnet.private[*].id }
output "security_group_id" { value = aws_security_group.services.id }
output "namespace_id" { value = aws_service_discovery_private_dns_namespace.this.id }
output "namespace_name" {
  description = "DNS suffix for service discovery: <service>.<namespace_name>"
  value       = local.namespace
}
output "public_subnet_ids" {
  description = "Public subnets for internet-facing load balancers (empty unless public_subnets = true)."
  value       = aws_subnet.public[*].id
}
output "namespace_arn" {
  description = "Cloud Map namespace ARN, for ECS Service Connect (ecs-service service_connect_namespace)."
  value       = aws_service_discovery_private_dns_namespace.this.arn
}
output "cidr" {
  description = "VPC CIDR block."
  value       = aws_vpc.this.cidr_block
}
output "region" {
  description = "Region of the network, taken from the provider (for ARNs and region settings in the root module, instead of a hard-coded region)."
  value       = data.aws_region.current.region
}
