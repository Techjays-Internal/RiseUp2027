# Offline plan tests (mock providers: no emulator, credentials or AWS charges).
mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "eu-west-1" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "000000000000" }
  }
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }
}

variables {
  name        = "finance-model"
  model_image = "000000000000.dkr.ecr.eu-west-1.amazonaws.com/finance/model:v1"
  kms_key_arn = "arn:aws:kms:eu-west-1:000000000000:key/11111111-2222-3333-4444-555555555555"
}

run "secure_defaults" {
  command = plan
  assert {
    condition     = aws_sagemaker_model.this.enable_network_isolation == true
    error_message = "the inference container must have no outbound network by default"
  }
  assert {
    condition     = aws_sagemaker_endpoint_configuration.this.kms_key_arn == var.kms_key_arn && aws_cloudwatch_log_group.this.kms_key_id == var.kms_key_arn
    error_message = "the ML volume and the log group must be encrypted with the given key"
  }
  assert {
    condition = (
      one(aws_sagemaker_endpoint_configuration.this.production_variants).instance_type == "ml.m5.large" &&
      one(aws_sagemaker_endpoint_configuration.this.production_variants).initial_instance_count == 1
    )
    error_message = "default variant: one ml.m5.large instance"
  }
  assert {
    condition     = length(aws_appautoscaling_target.this) == 0 && output.autoscaling_enabled == false
    error_message = "no autoscaling unless autoscaling_max_count is set"
  }
  assert {
    condition     = aws_cloudwatch_log_group.this.name == "/aws/sagemaker/Endpoints/finance-model" && aws_cloudwatch_log_group.this.retention_in_days == 365
    error_message = "the endpoint log group must be pre-created with retention"
  }
  assert {
    condition     = output.invoke_url == "https://runtime.sagemaker.eu-west-1.amazonaws.com/endpoints/finance-model/invocations"
    error_message = "the invoke URL must use the provider's region"
  }
}

run "role_scoped_to_repository" {
  command = plan
  assert {
    condition     = strcontains(aws_iam_role_policy.this.policy, "arn:aws:ecr:eu-west-1:000000000000:repository/finance/model")
    error_message = "image pull must be limited to the model's ECR repository"
  }
  assert {
    condition     = !strcontains(aws_iam_role_policy.this.policy, "repository/*") && !strcontains(aws_iam_role_policy.this.policy, "s3:GetObject") && !strcontains(aws_iam_role_policy.this.policy, "ec2:CreateNetworkInterface")
    error_message = "no wildcard repository, S3 or VPC permissions without an artefact or subnets"
  }
  assert {
    condition     = strcontains(aws_iam_role.this.assume_role_policy, "aws:SourceAccount")
    error_message = "the trust policy must carry confused-deputy protection"
  }
}

run "artefact_and_vpc" {
  command = plan
  variables {
    model_data_url     = "s3://models-bucket/finance/model.tar.gz"
    subnet_ids         = ["subnet-a", "subnet-b"]
    security_group_ids = ["sg-model"]
  }
  assert {
    condition     = strcontains(aws_iam_role_policy.this.policy, "arn:aws:s3:::models-bucket/finance/model.tar.gz")
    error_message = "the role may read exactly the model artefact"
  }
  assert {
    condition     = length(aws_sagemaker_model.this.vpc_config) == 1 && strcontains(aws_iam_role_policy.this.policy, "ec2:CreateNetworkInterface")
    error_message = "subnets must place the model in the VPC"
  }
}

run "non_ecr_image_needs_no_ecr_permissions" {
  command = plan
  variables {
    model_image = "registry.example.com/model:v1"
  }
  assert {
    condition     = !strcontains(aws_iam_role_policy.this.policy, "ecr:")
    error_message = "an image outside ECR needs no ECR permissions"
  }
}

run "autoscaling" {
  command = plan
  variables {
    initial_instance_count = 2
    autoscaling_max_count  = 4
  }
  assert {
    condition = (
      aws_appautoscaling_target.this[0].min_capacity == 2 &&
      aws_appautoscaling_target.this[0].max_capacity == 4 &&
      aws_appautoscaling_target.this[0].resource_id == "endpoint/finance-model/variant/AllTraffic"
    )
    error_message = "autoscaling must scale the AllTraffic variant between initial_instance_count and max"
  }
  assert {
    condition     = one(one(aws_appautoscaling_policy.this[0].target_tracking_scaling_policy_configuration).predefined_metric_specification).predefined_metric_type == "SageMakerVariantInvocationsPerInstance"
    error_message = "autoscaling must track invocations per instance"
  }
}

run "min_above_max_rejected" {
  command = plan
  variables {
    autoscaling_min_count = 3
    autoscaling_max_count = 2
  }
  expect_failures = [aws_appautoscaling_target.this]
}

run "vpc_needs_security_groups" {
  command = plan
  variables {
    subnet_ids = ["subnet-a"]
  }
  expect_failures = [aws_sagemaker_model.this]
}

run "invalid_inputs_rejected" {
  command = plan
  variables {
    name           = "bad_name"
    instance_type  = "m5.large"
    model_data_url = "https://example.com/model.tar.gz"
  }
  expect_failures = [var.name, var.instance_type, var.model_data_url]
}
