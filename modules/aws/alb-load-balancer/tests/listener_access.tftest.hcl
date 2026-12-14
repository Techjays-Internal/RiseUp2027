# Offline plan tests of who may reach the listener (mock provider: no emulator or credentials).
# Run alone with: terraform test -filter=tests/listener_access.tftest.hcl
mock_provider "aws" {
  mock_data "aws_vpc" {
    defaults = { cidr_block = "10.40.0.0/16" }
  }
}

variables {
  name                = "llm-gw"
  vpc_id              = "vpc-1"
  subnet_ids          = ["subnet-a", "subnet-b"]
  internet_facing     = true
  target_port         = 4000
  health_check_path   = "/health/liveliness"
  deletion_protection = false
}

run "nobody_by_default" {
  command = plan
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.listener) == 0
    error_message = "without allowed_cidrs the listener must admit nobody"
  }
}

run "operator_cidrs_only" {
  command = plan
  variables {
    allowed_cidrs = ["203.0.113.10/32", "198.51.100.0/28"]
  }
  assert {
    condition     = toset([for r in aws_vpc_security_group_ingress_rule.listener : r.cidr_ipv4]) == toset(["203.0.113.10/32", "198.51.100.0/28"])
    error_message = "the listener must admit exactly the given CIDRs"
  }
  assert {
    condition     = alltrue([for r in aws_vpc_security_group_ingress_rule.listener : r.from_port == 80 && r.to_port == 80])
    error_message = "without a certificate the listener port is 80"
  }
  assert {
    condition     = aws_vpc_security_group_egress_rule.targets.cidr_ipv4 == "10.40.0.0/16" && aws_vpc_security_group_egress_rule.targets.from_port == 4000
    error_message = "the load balancer may forward only to the target port inside the VPC"
  }
  assert {
    condition     = one(aws_lb_target_group.this.health_check).path == "/health/liveliness"
    error_message = "the health check must call the given liveness path"
  }
}

run "invalid_cidr_rejected" {
  command = plan
  variables {
    allowed_cidrs = ["203.0.113.10"]
  }
  expect_failures = [var.allowed_cidrs]
}

run "cloudfront_only_ignores_cidrs" {
  command = plan
  variables {
    allowed_cidrs   = ["0.0.0.0/0"]
    cloudfront_only = true
  }
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.listener) == 0 && length(aws_vpc_security_group_ingress_rule.cloudfront) == 1
    error_message = "behind CloudFront only the CloudFront prefix list may reach the listener"
  }
}
