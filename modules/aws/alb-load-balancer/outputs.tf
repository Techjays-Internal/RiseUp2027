output "dns_name" {
  description = "DNS name of the load balancer (health check: GET http(s)://<dns_name>/<path>)."
  value       = aws_lb.this.dns_name
}

output "arn" {
  description = "Load balancer ARN."
  value       = aws_lb.this.arn
}

output "target_group_arn" {
  description = "Target group ARN, for ECS service load_balancer blocks or attachments."
  value       = aws_lb_target_group.this.arn
}

output "security_group_id" {
  description = "Load balancer security group; allow it as a source on the targets' security group."
  value       = aws_security_group.this.id
}
