# Offline plan tests (mock providers: no emulator or credentials needed).
mock_provider "aws" {
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }
  mock_data "aws_region" {
    defaults = { region = "us-east-1" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "000000000000" }
  }
  mock_data "aws_ssm_parameter" {
    defaults = { value = "ami-0123456789abcdef0" }
  }
}

variables {
  name          = "bos-dev"
  vpc_id        = "vpc-0123456789abcdef0"
  subnet_id     = "subnet-0123456789abcdef0"
  allowed_cidrs = ["198.51.100.0/24"] # RFC 5737 documentation range
  bundle_bucket = "example-bundles"
  bundle_key    = "bos/releases/app.tar.gz"
  tags          = { managed-by = "infra-pilot", test = "ec2-compose-host" }
}

run "defaults_hardened" {
  command = plan

  assert {
    condition     = alltrue([for r in aws_vpc_security_group_ingress_rule.app : r.from_port != 22 && r.to_port != 22])
    error_message = "no ingress rule may open port 22"
  }
  assert {
    condition     = keys(aws_vpc_security_group_ingress_rule.app) == ["80-198.51.100.0/24"]
    error_message = "default ingress must be port 80 from allowed_cidrs only"
  }
  assert {
    condition     = aws_instance.this.metadata_options[0].http_tokens == "required"
    error_message = "IMDSv2 must be required"
  }
  assert {
    condition     = aws_instance.this.root_block_device[0].encrypted == true && aws_instance.this.root_block_device[0].volume_type == "gp3"
    error_message = "root volume must be encrypted gp3"
  }
  assert {
    condition     = aws_instance.this.instance_type == "t4g.small" && aws_instance.this.ami == "ami-0123456789abcdef0"
    error_message = "default must be t4g.small on the SSM-resolved AMI"
  }
  assert {
    condition     = aws_instance.this.disable_api_termination == false
    error_message = "termination protection must follow the variable (default false)"
  }
  assert {
    condition     = length(aws_eip.this) == 0 && aws_instance.this.associate_public_ip_address == false
    error_message = "no public address by default"
  }
  assert {
    condition     = length(aws_scheduler_schedule.start) == 0 && length(aws_scheduler_schedule.stop) == 0 && length(aws_iam_role.scheduler) == 0
    error_message = "schedule resources must not exist unless schedule_enabled"
  }
  assert {
    condition     = contains(jsondecode(aws_iam_role_policy.app.policy).Statement[0].Resource, "arn:aws:s3:::example-bundles/bos/releases/*")
    error_message = "S3 read must be scoped to the bundle prefix"
  }
  assert {
    condition     = contains(jsondecode(aws_iam_role_policy.app.policy).Statement[1].Resource, "arn:aws:ssm:us-east-1:000000000000:parameter/bos-dev/*")
    error_message = "SSM read must be scoped to /<name>/*"
  }
  assert {
    condition     = length(jsondecode(aws_iam_role_policy.app.policy).Statement) == 2
    error_message = "no KMS statement without kms_key_arn"
  }
}

run "bootstrap_renders_compose_command" {
  command = plan
  variables {
    compose_files    = ["docker-compose.yml", "docker-compose.prod.yml"]
    compose_profiles = ["web", "worker"]
    pre_up_commands  = ["echo pre-marker"]
    post_up_commands = ["echo post-marker"]
    swap_size_gb     = 2
  }
  assert {
    condition     = strcontains(local.user_data, "docker compose -f 'docker-compose.yml' -f 'docker-compose.prod.yml' --profile 'web' --profile 'worker' --env-file \"$WORK/.env\" up -d --build")
    error_message = "compose command must join compose_files and compose_profiles"
  }
  assert {
    condition     = strcontains(local.user_data, "echo pre-marker") && strcontains(local.user_data, "echo post-marker")
    error_message = "pre/post up commands must be rendered"
  }
  assert {
    condition     = strcontains(local.user_data, "s3://example-bundles/bos/releases/app.tar.gz") && strcontains(local.user_data, "--path \"/bos-dev/\"")
    error_message = "bundle download and SSM parameter path must be rendered"
  }
  assert {
    condition     = strcontains(local.user_data, "count=$((2 * 1024))") && strcontains(local.user_data, "/var/log/app-bootstrap.log")
    error_message = "swap size and bootstrap log must be rendered"
  }
}

run "compose_workdir_default_is_bundle_root" {
  command = plan
  assert {
    condition     = strcontains(local.user_data, "WORK=\"$APP/.\"") && strcontains(local.user_data, "cd \"$WORK\"")
    error_message = "by default the compose project is the bundle root"
  }
  assert {
    condition     = strcontains(local.user_data, "if [ \".\" = \".\" ] && [ -f \"$APP/.infra-pilot-compose-dir\" ]")
    error_message = "with the default workdir, the bundle's compose directory marker must be honoured"
  }
  assert {
    condition     = strcontains(local.user_data, "until aws s3api head-object --bucket \"example-bundles\" --key \"bos/releases/app.tar.gz\"") && strcontains(local.user_data, "-ge 90 ]")
    error_message = "first boot must wait for a bundle uploaded right after the apply"
  }
}

run "compose_workdir_sibling_layout" {
  command = plan
  variables {
    compose_workdir = "bos-v1.5"
  }
  assert {
    condition     = strcontains(local.user_data, "WORK=\"$APP/bos-v1.5\"") && strcontains(local.user_data, "> \"$WORK/.env.new\"")
    error_message = "compose commands and the .env must use the compose directory inside the bundle"
  }
}

run "rejects_compose_workdir_escape" {
  command = plan
  variables {
    compose_workdir = "../etc"
  }
  expect_failures = [var.compose_workdir]
}

run "kms_and_staging_protection" {
  command = plan
  variables {
    kms_key_arn            = "arn:aws:kms:us-east-1:000000000000:key/00000000-0000-0000-0000-000000000000"
    termination_protection = true
    eip_enabled            = true
  }
  assert {
    condition     = aws_instance.this.disable_api_termination == true
    error_message = "termination protection must follow the variable"
  }
  assert {
    condition     = aws_instance.this.root_block_device[0].kms_key_id == "arn:aws:kms:us-east-1:000000000000:key/00000000-0000-0000-0000-000000000000"
    error_message = "root volume must use the given key"
  }
  assert {
    condition     = jsondecode(aws_iam_role_policy.app.policy).Statement[2].Action == ["kms:Decrypt"]
    error_message = "kms:Decrypt must be granted on the given key"
  }
  assert {
    condition     = length(aws_eip.this) == 1
    error_message = "EIP must be created when eip_enabled"
  }
}

run "schedule_enabled" {
  command = plan
  variables {
    schedule_enabled = true
  }
  assert {
    condition     = length(aws_scheduler_schedule.start) == 1 && length(aws_scheduler_schedule.stop) == 1 && length(aws_iam_role.scheduler) == 1
    error_message = "start/stop schedules and their role must exist when schedule_enabled"
  }
  assert {
    condition     = aws_scheduler_schedule.stop[0].target[0].arn == "arn:aws:scheduler:::aws-sdk:ec2:stopInstances"
    error_message = "stop schedule must target ec2:StopInstances"
  }
  assert {
    condition     = jsondecode(aws_iam_role.scheduler[0].assume_role_policy).Statement[0].Principal.Service == "scheduler.amazonaws.com"
    error_message = "scheduler role must trust scheduler.amazonaws.com"
  }
}

run "rejects_world_open_without_allow_public" {
  command = plan
  variables {
    allowed_cidrs = ["0.0.0.0/0"]
  }
  expect_failures = [var.allowed_cidrs]
}

run "allows_world_open_with_allow_public" {
  command = plan
  variables {
    allowed_cidrs = ["0.0.0.0/0"]
    allow_public  = true
    ingress_ports = [80, 443]
  }
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.app) == 2
    error_message = "one rule per port and CIDR"
  }
}

run "rejects_ssh_port" {
  command = plan
  variables {
    ingress_ports = [80, 22]
  }
  expect_failures = [var.ingress_ports]
}

run "rejects_x86_instance_type" {
  command = plan
  variables {
    instance_type = "t3.small"
  }
  expect_failures = [var.instance_type]
}

run "egress_is_https_and_http_only" {
  command = plan
  variables {
    name          = "app"
    vpc_id        = "vpc-123"
    subnet_id     = "subnet-123"
    allowed_cidrs = ["10.0.0.1/32"]
    bundle_bucket = "b"
    bundle_key    = "k.tar.gz"
    compose_files = ["docker-compose.yml"]
  }
  assert {
    condition     = length(aws_vpc_security_group_egress_rule.web) == 2 && alltrue([for r in aws_vpc_security_group_egress_rule.web : r.ip_protocol == "tcp"])
    error_message = "outbound must be TCP 443 and 80 only, never all protocols"
  }
}
