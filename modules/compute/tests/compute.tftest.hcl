# terraform test for the compute module: plans against a mocked AWS provider, so it runs with no cloud account.
#   cd modules/compute && terraform init -backend=false && terraform test

mock_provider "aws" {
  mock_data "aws_partition" {
    defaults = { partition = "aws" } # mocks invent random strings; ARNs must still validate
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  mock_resource "aws_eip" {
    defaults = { public_ip = "203.0.113.10" }
  }
}

variables {
  name                       = "bos-test"
  bos_env                    = "dev"
  ssm_prefix                 = "/bos-test"
  vpc_id                     = "vpc-0123456789abcdef0"
  subnet_id                  = "subnet-0123456789abcdef0"
  ami_id                     = "ami-0123456789abcdef0"
  parameter_read_policy_json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
  snapshot_tag_value         = "bos-test"
  security_group_ids         = ["sg-0123456789abcdef0"]
}

run "safe_defaults" {
  command = plan

  assert {
    condition     = aws_instance.host.metadata_options[0].http_tokens == "required"
    error_message = "IMDSv2 must be required."
  }
  assert {
    condition     = aws_instance.host.metadata_options[0].http_put_response_hop_limit == 1
    error_message = "Hop limit must be 1 so containers cannot reach the host role."
  }
  assert {
    condition     = aws_instance.host.root_block_device[0].encrypted
    error_message = "The root volume must be encrypted."
  }
  assert {
    condition     = aws_instance.host.disable_api_termination
    error_message = "Termination protection must default to on."
  }
  # No SSH key pair: key_name is computed (unknown at plan, random under a mock), so it can't be asserted here.
  # The module never sets it, and plan_summary.py flags any key pair in a real plan.
  assert {
    condition     = aws_instance.host.root_block_device[0].tags["Snapshot"] == "bos-test"
    error_message = "The root volume must carry the Snapshot tag the DLM policy targets."
  }
}

run "hostname_from_elastic_ip" {
  command = apply # mocked: nothing is created

  assert {
    condition     = output.hostname == "203-0-113-10.sslip.io"
    error_message = "SERVER_HOSTNAME must be the Elastic IP with dashes at sslip.io."
  }
}

run "refuses_unknown_bos_env" {
  command = plan
  variables {
    bos_env = "staging"
  }
  expect_failures = [var.bos_env]
}

run "data_volume_attached_and_mounted" {
  command   = apply              # mocked: nothing is created; the hostname in user_data is known only after the (mock) Elastic IP
  state_key = "with_data_volume" # fresh state: the apply run above holds an instance whose user_data is ignore_changes
  variables {
    attach_data_volume = true
    data_volume_id     = "vol-0123456789abcdef0"
  }

  assert {
    condition     = length(aws_volume_attachment.data) == 1 && aws_volume_attachment.data[0].stop_instance_before_detaching
    error_message = "A data volume must be attached, stopping the instance before detaching."
  }
  assert {
    condition     = strcontains(aws_instance.host.user_data, "nvme-Amazon_Elastic_Block_Store_vol0123456789abcdef0")
    error_message = "The user data must find the data volume by its EBS serial."
  }
  assert {
    condition     = output.data_mount == "/var/lib/docker"
    error_message = "The data volume holds /var/lib/docker."
  }
}

run "no_data_volume_by_default" {
  command = plan

  assert {
    condition     = length(aws_volume_attachment.data) == 0 && output.data_mount == null
    error_message = "Without attach_data_volume nothing is attached."
  }
}

run "attach_without_volume_id_refused" {
  command   = plan
  state_key = "bad_attach"
  variables {
    attach_data_volume = true
  }
  expect_failures = [aws_volume_attachment.data]
}
