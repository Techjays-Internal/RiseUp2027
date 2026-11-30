# The BOS host's network boundary: one security group, web ports in, everything out.
# Shaped like today's hand-built servers (BOS docs/AWS-ACCESS.md): no SSH and no port 22, because access is SSM
# Session Manager only. Caddy publishes 80 (ACME challenge, redirect), 443/tcp and 443/udp (HTTP/3).
# Split out of the Week 1 host module so the boundary can be reviewed, tested and changed on its own.

resource "aws_security_group" "host" {
  #checkov:skip=CKV2_AWS_5:Attached by modules/compute (vpc_security_group_ids); a static scan of this module alone cannot see across the module boundary. The plan-mode gate sees the whole environment.
  #checkov:skip=CKV_AWS_260:Same decision as on the web rule below: port 80 serves Caddy's ACME challenge and the HTTPS redirect. In plans of an existing environment the rules also appear inside the group.
  #checkov:skip=CKV_AWS_382:Same decision as on the egress rule below: the host pulls packages, images and repos. In plans of an existing environment the rules also appear inside the group.
  name        = "${var.name}-host"
  description = "BOS host: HTTP and HTTPS in (Caddy), all out"
  vpc_id      = var.vpc_id

  tags = merge(var.tags, { Name = "${var.name}-host" })
}

resource "aws_vpc_security_group_ingress_rule" "web" {
  #checkov:skip=CKV_AWS_260:Port 80 is open on purpose: Caddy answers the ACME HTTP-01 challenge and redirects to HTTPS (docker-compose.server.yml publishes 80).
  for_each = { for pair in setproduct(var.ingress_cidrs, [80, 443]) : "${pair[0]}-${pair[1]}" => pair }

  security_group_id = aws_security_group.host.id
  description       = each.value[1] == 80 ? "HTTP: ACME challenge and redirect to HTTPS" : "HTTPS: Mission Control and the API"
  cidr_ipv4         = each.value[0]
  from_port         = each.value[1]
  to_port           = each.value[1]
  ip_protocol       = "tcp"
}

# HTTP/3: Caddy publishes 443/udp too (docker-compose.server.yml).
resource "aws_vpc_security_group_ingress_rule" "quic" {
  for_each = var.enable_http3 ? toset(var.ingress_cidrs) : toset([])

  security_group_id = aws_security_group.host.id
  description       = "HTTP/3 (QUIC) to Caddy"
  cidr_ipv4         = each.value
  from_port         = 443
  to_port           = 443
  ip_protocol       = "udp"
}

resource "aws_vpc_security_group_egress_rule" "all" {
  #checkov:skip=CKV_AWS_382:The host pulls OS packages, container images and git repos from the internet; egress is not narrowed.
  security_group_id = aws_security_group.host.id
  description       = "Packages, images, GitHub, SSM and AWS APIs"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}
