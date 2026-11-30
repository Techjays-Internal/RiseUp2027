output "security_group_id" {
  description = "The host's security group."
  value       = aws_security_group.host.id
}

output "open_tcp_ports" {
  description = "TCP ports open to ingress_cidrs (for the review summary and tests)."
  value       = sort(distinct([for r in aws_vpc_security_group_ingress_rule.web : r.from_port]))
}
