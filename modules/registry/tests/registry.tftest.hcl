# terraform test for the registry module: mocked AWS, no cloud account.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  mock_resource "aws_ecr_repository" {
    defaults = { repository_url = "000000000000.dkr.ecr.us-east-1.amazonaws.com/bos-test/x" }
  }
}

variables {
  name        = "bos-test"
  kms_key_arn = "arn:aws:kms:us-east-1:000000000000:key/00000000-0000-0000-0000-000000000000"
}

run "one_private_immutable_scanned_repository_per_image" {
  command = apply # mocked: resolves the repository URLs for the outputs

  assert {
    condition     = length(aws_ecr_repository.this) == 4 && contains(keys(aws_ecr_repository.this), "mission-control")
    error_message = "One repository per image BOS builds."
  }
  assert {
    condition     = alltrue([for r in aws_ecr_repository.this : r.image_tag_mutability == "IMMUTABLE"])
    error_message = "Tags must be immutable: a release id always means the same image."
  }
  assert {
    condition     = alltrue([for r in aws_ecr_repository.this : r.image_scanning_configuration[0].scan_on_push])
    error_message = "Every pushed image must be scanned."
  }
  assert {
    condition     = alltrue([for r in aws_ecr_repository.this : r.encryption_configuration[0].encryption_type == "KMS"])
    error_message = "Images must be encrypted with the environment's KMS key."
  }
  assert {
    condition     = alltrue([for r in aws_ecr_repository.this : r.force_delete])
    error_message = "Teardown must remove the repositories with their images in one step."
  }
  assert {
    condition     = output.registry == "000000000000.dkr.ecr.us-east-1.amazonaws.com"
    error_message = "The registry output is the host part of a repository URL."
  }
}

run "refuses_unscoped_name" {
  command = plan
  variables {
    name = "anything"
  }
  expect_failures = [var.name]
}

run "keeps_a_rollback" {
  command = plan
  variables {
    keep_images = 1
  }
  expect_failures = [var.keep_images]
}
