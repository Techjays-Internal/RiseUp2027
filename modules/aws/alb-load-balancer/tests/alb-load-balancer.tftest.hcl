# Integration test against the local emulator (AWS_ENDPOINT_URL=http://localhost:4566).
provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
}

run "network" {
  command = apply
  module {
    source = "../vpc-network"
  }
  variables {
    name = "agc-alb"
    cidr = "10.62.0.0/16"
  }
}

run "internal_http" {
  command = apply

  variables {
    name          = "agc-alb-test"
    vpc_id        = run.network.vpc_id
    subnet_ids    = run.network.subnet_ids
    allowed_cidrs = ["10.62.0.0/16"]
    target_type   = "ip"
    target_port   = 8080
    # Disposable test environment: allow terraform test to destroy the load balancer.
    deletion_protection = false
    tags                = { managed-by = "infra-pilot", test = "alb-load-balancer" }
  }

  assert {
    condition     = aws_lb.this.internal
    error_message = "the load balancer must be internal by default"
  }
  assert {
    condition     = aws_lb.this.drop_invalid_header_fields
    error_message = "invalid headers must be dropped"
  }
  assert {
    condition     = length(output.dns_name) > 0 && length(output.target_group_arn) > 0
    error_message = "DNS name or target group missing"
  }
}
