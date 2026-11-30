# terraform test for the image-build module: mocked AWS, no cloud account.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

variables {
  name                      = "bos-test"
  account_id                = "000000000000"
  region                    = "us-east-1"
  kms_key_arn               = "arn:aws:kms:us-east-1:000000000000:key/00000000-0000-0000-0000-000000000000"
  artifacts_bucket          = "bos-test-artifacts-000000000000"
  read_releases_policy_json = "{}"
  registry                  = "000000000000.dkr.ecr.us-east-1.amazonaws.com"
  repository_prefix         = "bos-test"
  images                    = ["memory", "brain", "salesops", "mission-control"]
  push_policy_json          = "{}"
}

run "on_demand_arm64_build_of_a_verified_bundle" {
  command = plan

  assert {
    condition     = aws_codebuild_project.images.environment[0].type == "ARM_CONTAINER"
    error_message = "Images must be built for arm64, the Graviton host's architecture."
  }
  assert {
    condition     = length(aws_codebuild_project.images.source) == 1 && one(aws_codebuild_project.images.source).type == "NO_SOURCE"
    error_message = "No repository source, so no webhook or trigger: only scripts/app.sh starts a build."
  }
  assert {
    condition     = strcontains(one(aws_codebuild_project.images.source).buildspec, "sha256sum --check --strict SHA256SUMS")
    error_message = "The build must verify the release bundle before building it."
  }
  assert {
    condition     = strcontains(one(aws_codebuild_project.images.source).buildspec, "docker compose -f docker-compose.yml build")
    error_message = "The build must run BOS's own compose build, unchanged."
  }
  assert {
    condition     = strcontains(one(aws_codebuild_project.images.source).buildspec, "VITE_ANALYTICS_ENABLED=false")
    error_message = "Images are built as a sandbox host would build them: analytics off."
  }
  assert {
    condition     = aws_codebuild_project.images.encryption_key == var.kms_key_arn && aws_cloudwatch_log_group.build.kms_key_id == var.kms_key_arn
    error_message = "The project and its logs must use the environment's KMS key."
  }
}

run "refuses_x86_sizes_it_cannot_run" {
  command = plan
  variables {
    compute_type = "BUILD_GENERAL1_MEDIUM"
  }
  expect_failures = [var.compute_type]
}
