# Integration test against the local emulator (AWS_ENDPOINT_URL=http://localhost:4566).
# On Floci the instance is a Docker container from the AMI's mapped image and user data runs inside it.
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
    name = "agc-ec2"
    cidr = "10.61.0.0/16"
  }
}

run "instance" {
  command = apply

  variables {
    name      = "agc-ec2-test"
    ami       = "ami-amazonlinux2023"
    vpc_id    = run.network.vpc_id
    subnet_id = run.network.subnet_ids[0]
    app_port  = 8080
    # Floci AMIs have no block-device mappings, so the root volume block cannot be applied there.
    configure_root_volume = false
    # Proves user data executes on the emulator (no Docker-in-Docker there).
    user_data = "#!/bin/bash\necho infra-pilot-user-data-ran > /tmp/infra-pilot-user-data\n"
    tags      = { managed-by = "infra-pilot", test = "ec2-instance" }
  }

  assert {
    condition     = aws_instance.this.metadata_options[0].http_tokens == "required"
    error_message = "IMDSv2 must be required"
  }
  assert {
    condition     = aws_instance.this.associate_public_ip_address == false
    error_message = "no public IP by default"
  }
  assert {
    condition     = startswith(output.instance_id, "i-")
    error_message = "instance ID missing"
  }
}
