# Optional security group for this service alone (create_security_group = true): the service port
# is reachable only from the listed security groups, and outbound traffic is limited to
# egress_rules (HTTPS by default). Terraform removes AWS's default allow-all egress rule.
resource "aws_security_group" "this" {
  count       = var.create_security_group ? 1 : 0
  name        = "${local.role_prefix}-svc"
  description = "ECS service ${var.name}: ingress from listed security groups only, limited egress"
  vpc_id      = var.vpc_id
  tags        = merge(var.tags, { Name = "${var.cluster_name}-${var.name}" })

  lifecycle {
    precondition {
      condition     = var.vpc_id != null
      error_message = "vpc_id is required when create_security_group is true."
    }
  }
}

# count, not for_each: the IDs are unknown until apply, the list length is known at plan time.
resource "aws_vpc_security_group_ingress_rule" "service" {
  count                        = var.create_security_group && var.port != null ? length(var.ingress_from_security_group_ids) : 0
  security_group_id            = aws_security_group.this[0].id
  description                  = "Service port from an allowed security group"
  ip_protocol                  = "tcp"
  from_port                    = var.port
  to_port                      = var.port
  referenced_security_group_id = var.ingress_from_security_group_ids[count.index]
  tags                         = var.tags
}

resource "aws_vpc_security_group_egress_rule" "this" {
  count                        = var.create_security_group ? length(var.egress_rules) : 0
  security_group_id            = aws_security_group.this[0].id
  description                  = var.egress_rules[count.index].description
  ip_protocol                  = "tcp"
  from_port                    = var.egress_rules[count.index].port
  to_port                      = var.egress_rules[count.index].port
  cidr_ipv4                    = var.egress_rules[count.index].cidr_ipv4
  referenced_security_group_id = var.egress_rules[count.index].security_group_id
  tags                         = var.tags
}
