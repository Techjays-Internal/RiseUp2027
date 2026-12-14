# Offline plan tests (mock provider: no emulator or credentials needed).
mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "eu-west-1" }
  }
  mock_data "aws_availability_zones" {
    defaults = { names = ["eu-west-1a", "eu-west-1b", "eu-west-1c"] }
  }
}

variables {
  name = "net-test"
}

run "region_and_zones_from_provider" {
  command = plan
  assert {
    condition     = output.region == "eu-west-1"
    error_message = "the region must come from the provider, not a default"
  }
  assert {
    condition     = [for s in aws_subnet.private : s.availability_zone] == ["eu-west-1a", "eu-west-1b"]
    error_message = "the first az_count zones of the provider's region must be used"
  }
}

run "workload_ingress_only_from_vpc" {
  command = plan
  assert {
    condition     = alltrue([for r in aws_security_group.services.ingress : length(r.cidr_blocks) == 1 && r.cidr_blocks[0] == "10.40.0.0/16"])
    error_message = "the shared workload security group must admit traffic only from inside the VPC"
  }
}

run "s3_gateway_endpoint_with_nat" {
  command = plan
  variables {
    public_subnets    = true
    gateway_endpoints = ["s3"]
  }
  assert {
    condition     = aws_vpc_endpoint.gateway["s3"].service_name == "com.amazonaws.eu-west-1.s3" && length(aws_nat_gateway.this) == 1
    error_message = "the S3 gateway endpoint must be created in the provider's region next to one NAT gateway"
  }
}
