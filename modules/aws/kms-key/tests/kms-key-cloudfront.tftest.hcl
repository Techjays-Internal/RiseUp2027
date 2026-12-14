# Offline plan tests (mock providers: no emulator or credentials needed).
mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "us-east-1" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "000000000000" }
  }
}

variables {
  name = "site-dev"
  tags = { managed-by = "infra-pilot", test = "kms-key" }
}

run "default_has_no_cloudfront_access" {
  command = plan
  assert {
    condition     = !strcontains(aws_kms_key.this.policy, "cloudfront.amazonaws.com")
    error_message = "CloudFront must not get decrypt access unless allow_cloudfront_decrypt is set."
  }
}

run "static_site_cloudfront_decrypt" {
  command = plan
  variables {
    allow_cloudfront_decrypt = true
  }
  assert {
    condition     = length([for s in jsondecode(aws_kms_key.this.policy).Statement : s if s.Sid == "CloudFrontDecrypt" && s.Action == ["kms:Decrypt"] && s.Condition.StringEquals["aws:SourceAccount"] == "000000000000"]) == 1
    error_message = "CloudFront may only decrypt, and only for distributions of this account."
  }
}
