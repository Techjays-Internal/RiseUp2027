# Offline plan tests of the task role's extra permissions (mock providers).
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
  name               = "gateway"
  cluster_arn        = "arn:aws:ecs:us-east-1:000000000000:cluster/llm"
  cluster_name       = "llm"
  image              = "nginx:1.27"
  port               = 4000
  subnet_ids         = ["subnet-a", "subnet-b"]
  security_group_ids = ["sg-1"]
  namespace_id       = "ns-1"
}

run "no_task_policy_by_default" {
  command = plan
  assert {
    condition     = length(aws_iam_role_policy.task) == 0
    error_message = "the task role must have no permissions unless statements are given"
  }
}

run "bedrock_invoke_on_named_models" {
  command = plan
  variables {
    task_policy_statements = [{
      Effect   = "Allow"
      Action   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
      Resource = ["arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-micro-v1:0"]
    }]
  }
  assert {
    condition     = length(aws_iam_role_policy.task) == 1 && strcontains(aws_iam_role_policy.task[0].policy, "bedrock:InvokeModel")
    error_message = "the task policy must contain the given statement"
  }
}

run "wildcard_actions_rejected" {
  command = plan
  variables {
    task_policy_statements = [{ Effect = "Allow", Action = ["bedrock:*"], Resource = ["*"] }]
  }
  expect_failures = [var.task_policy_statements]
}

run "allow_on_any_resource_rejected" {
  command = plan
  variables {
    task_policy_statements = [{ Effect = "Allow", Action = ["s3:GetObject"], Resource = "*" }]
  }
  expect_failures = [var.task_policy_statements]
}

run "allow_on_any_resource_in_list_rejected" {
  command = plan
  variables {
    task_policy_statements = [{ Effect = "Allow", Action = ["s3:GetObject"], Resource = ["arn:aws:s3:::bucket/*", "*"] }]
  }
  expect_failures = [var.task_policy_statements]
}

run "not_action_rejected" {
  command = plan
  variables {
    task_policy_statements = [{ Effect = "Allow", NotAction = ["iam:CreateUser"], Resource = ["arn:aws:s3:::bucket/*"] }]
  }
  expect_failures = [var.task_policy_statements]
}

run "pass_role_rejected" {
  command = plan
  variables {
    task_policy_statements = [{ Effect = "Allow", Action = ["IAM:PassRole"], Resource = ["arn:aws:iam::000000000000:role/app"] }]
  }
  expect_failures = [var.task_policy_statements]
}

run "iam_wildcard_rejected" {
  command = plan
  variables {
    task_policy_statements = [{ Effect = "Allow", Action = ["iam:Pass*"], Resource = ["arn:aws:iam::000000000000:role/app"] }]
  }
  expect_failures = [var.task_policy_statements]
}

run "deny_on_any_resource_allowed" {
  command = plan
  variables {
    task_policy_statements = [{ Effect = "Deny", Action = ["s3:DeleteObject"], Resource = "*" }]
  }
  assert {
    condition     = length(aws_iam_role_policy.task) == 1
    error_message = "a Deny statement on every resource only narrows permissions and must be accepted"
  }
}
