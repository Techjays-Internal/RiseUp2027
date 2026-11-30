# terraform test for the secrets module, against a mocked AWS provider (no cloud account).
# The random provider is real: mocks do not support ephemeral resources yet, and random runs locally anyway.

mock_provider "aws" {
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }
  mock_data "aws_region" {
    defaults = { region = "us-east-1" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

variables {
  parameter_prefix = "/bos-test"
  account_id       = "000000000000"
  kms_key_arn      = "arn:aws:kms:us-east-1:000000000000:key/00000000-0000-0000-0000-000000000000"
}

run "creates_everything_env_from_ssm_requires" {
  command = plan

  assert {
    condition = length(setsubtract(
      ["POSTGRES_PASSWORD", "MEMORY_DB_PASSWORD", "SALESOPS_DB_PASSWORD", "BRAIN_DB_PASSWORD", "BRAIN_SERVER_TOKEN",
        "CONNECTOR_TOKEN", "SALESOPS_SESSION_SECRET", "BOSM_SESSION_SECRET", "PERSON_TOKEN_ENCRYPTION_KEY",
      "GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET", "MEMORY_TOKEN", "MEMORY_OPS_TOKEN", "BRAIN_MODEL"],
      [for n in output.parameter_names : trimprefix(n, "/bos-test/")]
    )) == 0
    error_message = "Every parameter in env-from-ssm.py's REQUIRED list must exist."
  }
  assert {
    condition     = alltrue([for p in aws_ssm_parameter.generated : p.type == "SecureString"])
    error_message = "Generated secrets must be SecureStrings."
  }
  assert {
    condition     = aws_ssm_parameter.setting["BRAIN_MODEL"].value == "fake"
    error_message = "The sandbox default model is the fake model."
  }
}

run "refuses_production_prefix" {
  command = plan
  variables {
    parameter_prefix = "/salesops-v15"
  }
  expect_failures = [var.parameter_prefix]
}

run "refuses_dev_server_prefix" {
  command = plan
  variables {
    parameter_prefix = "/salesops-dev"
  }
  expect_failures = [var.parameter_prefix]
}

run "refuses_unknown_model" {
  command = plan
  variables {
    settings = { BRAIN_MODEL = "gpt" }
  }
  expect_failures = [var.settings]
}
