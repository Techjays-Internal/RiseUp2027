# terraform test for the security module: mocked AWS, no cloud account.
#   cd modules/security && terraform init -backend=false && terraform test

mock_provider "aws" {}

variables {
  name   = "bos-test"
  vpc_id = "vpc-0123456789abcdef0"
}

run "only_web_ports_open" {
  command = plan

  assert {
    condition     = alltrue([for r in aws_vpc_security_group_ingress_rule.web : contains([80, 443], r.from_port) && r.from_port == r.to_port])
    error_message = "Only 80 and 443 may be open."
  }
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.web) == 2 && length(aws_vpc_security_group_ingress_rule.quic) == 1
    error_message = "One CIDR gives two TCP rules (80, 443) and one UDP rule (443)."
  }
}

run "no_ssh_even_with_two_cidrs" {
  command = plan
  variables {
    ingress_cidrs = ["203.0.113.0/24", "198.51.100.0/24"]
  }

  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.web) == 4 && !contains([for r in aws_vpc_security_group_ingress_rule.web : r.from_port], 22)
    error_message = "Two CIDRs give four rules, none on 22."
  }
}

run "refuses_bad_cidr" {
  command = plan
  variables {
    ingress_cidrs = ["anywhere"]
  }
  expect_failures = [var.ingress_cidrs]
}
