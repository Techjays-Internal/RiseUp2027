# Offline plan tests of the container and network hardening inputs (mock providers).
mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "us-east-1" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}
mock_provider "random" {}

variables {
  name               = "model"
  cluster_arn        = "arn:aws:ecs:us-east-1:000000000000:cluster/llm"
  cluster_name       = "llm"
  image              = "nginx:1.27"
  port               = 8080
  subnet_ids         = ["subnet-a", "subnet-b"]
  security_group_ids = ["sg-shared"]
  namespace_id       = "ns-1"
}

run "defaults_unchanged" {
  command = plan
  assert {
    condition     = length(aws_security_group.this) == 0 && length(aws_vpc_security_group_egress_rule.this) == 0
    error_message = "no security group may be created unless create_security_group is true"
  }
  assert {
    condition     = one(aws_ecs_service.this.network_configuration).security_groups == toset(["sg-shared"])
    error_message = "the caller's security groups must be used unchanged by default"
  }
  assert {
    condition     = jsondecode(aws_ecs_task_definition.this.container_definitions)[0].readonlyRootFilesystem == false
    error_message = "the root filesystem stays writable by default"
  }
}

run "init_image_pinned_by_digest" {
  command = plan
  variables {
    config_files = { "/etc/app/app.yaml" = "a: 1" }
  }
  assert {
    condition     = can(regex("@sha256:[0-9a-f]{64}$", jsondecode(aws_ecs_task_definition.this.container_definitions)[0].image))
    error_message = "the default init image must be pinned by digest"
  }
  assert {
    condition     = jsondecode(aws_ecs_task_definition.this.container_definitions)[0].readonlyRootFilesystem == true
    error_message = "the init container writes only to volumes and must have a read-only root filesystem"
  }
}

run "read_only_with_writable_tmp" {
  command = plan
  variables {
    read_only_root_filesystem = true
    writable_paths            = ["/tmp"]
    config_files              = { "/app/config/c.yaml" = "x: 1" }
  }
  assert {
    condition = (
      jsondecode(aws_ecs_task_definition.this.container_definitions)[1].readonlyRootFilesystem == true &&
      contains([for m in jsondecode(aws_ecs_task_definition.this.container_definitions)[1].mountPoints : "${m.containerPath}:${m.readOnly}"], "/tmp:false") &&
      contains([for m in jsondecode(aws_ecs_task_definition.this.container_definitions)[1].mountPoints : "${m.containerPath}:${m.readOnly}"], "/app/config:true")
    )
    error_message = "the app must get a read-only root, a writable /tmp volume and a read-only config volume"
  }
}

run "writable_path_must_be_absolute" {
  command = plan
  variables {
    writable_paths = ["tmp"]
  }
  expect_failures = [var.writable_paths]
}

run "writable_path_must_not_be_config_dir" {
  command = plan
  variables {
    writable_paths = ["/app/config"]
    config_files   = { "/app/config/c.yaml" = "x: 1" }
  }
  expect_failures = [aws_ecs_task_definition.this]
}

run "own_security_group" {
  command = plan
  variables {
    security_group_ids              = []
    create_security_group           = true
    vpc_id                          = "vpc-1"
    ingress_from_security_group_ids = ["sg-gateway"]
  }
  assert {
    condition     = length(aws_security_group.this) == 1 && aws_security_group.this[0].vpc_id == "vpc-1"
    error_message = "the service security group must be created in the given VPC"
  }
  assert {
    condition = (
      length(aws_vpc_security_group_ingress_rule.service) == 1 &&
      aws_vpc_security_group_ingress_rule.service[0].referenced_security_group_id == "sg-gateway" &&
      aws_vpc_security_group_ingress_rule.service[0].from_port == 8080 &&
      aws_vpc_security_group_ingress_rule.service[0].to_port == 8080
    )
    error_message = "ingress must be the service port from the allowed security group only"
  }
  assert {
    condition = (
      length(aws_vpc_security_group_egress_rule.this) == 1 &&
      aws_vpc_security_group_egress_rule.this[0].from_port == 443 &&
      aws_vpc_security_group_egress_rule.this[0].to_port == 443
    )
    error_message = "default egress must be HTTPS only"
  }
}

run "egress_to_security_group" {
  command = plan
  variables {
    create_security_group = true
    vpc_id                = "vpc-1"
    egress_rules = [
      { description = "HTTPS", port = 443, cidr_ipv4 = "0.0.0.0/0" },
      { description = "model", port = 8080, security_group_id = "sg-model" },
    ]
  }
  assert {
    condition     = aws_vpc_security_group_egress_rule.this[1].referenced_security_group_id == "sg-model" && aws_vpc_security_group_egress_rule.this[1].cidr_ipv4 == null
    error_message = "an egress rule may target a security group instead of a CIDR"
  }
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.service) == 0
    error_message = "no ingress unless sources are listed"
  }
}

run "egress_rule_needs_one_destination" {
  command = plan
  variables {
    create_security_group = true
    vpc_id                = "vpc-1"
    egress_rules          = [{ description = "both", port = 443, cidr_ipv4 = "0.0.0.0/0", security_group_id = "sg-x" }]
  }
  expect_failures = [var.egress_rules]
}

run "own_security_group_needs_vpc" {
  command = plan
  variables {
    create_security_group = true
  }
  expect_failures = [aws_security_group.this]
}

run "some_security_group_required" {
  command = plan
  variables {
    security_group_ids = []
  }
  expect_failures = [aws_ecs_service.this]
}
