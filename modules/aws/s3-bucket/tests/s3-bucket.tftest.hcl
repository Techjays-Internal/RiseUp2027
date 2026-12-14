# Applies against the local emulator (AWS_ENDPOINT_URL=http://localhost:4566), asserts, then destroys.
provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
  s3_use_path_style           = true
}

run "kms" {
  module {
    source = "../kms-key"
  }
  variables {
    name = "agd-s3-bucket"
  }
}

run "logs" {
  # Separate state so the main bucket run does not replace the log bucket.
  state_key = "logs"
  variables {
    name          = "agd-s3-logs"
    kms_key_arn   = run.kms.key_arn
    force_destroy = true
  }
}

run "bucket" {
  variables {
    name                         = "agd-s3-bucket"
    kms_key_arn                  = run.kms.key_arn
    access_log_bucket            = run.logs.bucket_name
    cloudfront_distribution_arns = ["arn:aws:cloudfront::000000000000:distribution/EAGDTEST"]
    force_destroy                = true
    lifecycle_rules              = [{ id = "archive-logs", prefix = "logs/", transition_days = 30, expiration_days = 365 }]
  }

  assert {
    condition     = output.bucket_name == "agd-s3-bucket"
    error_message = "bucket name mismatch"
  }
  assert {
    condition     = aws_s3_bucket_public_access_block.this.block_public_acls && aws_s3_bucket_public_access_block.this.restrict_public_buckets
    error_message = "public access must be blocked"
  }
  assert {
    condition     = one(one(aws_s3_bucket_server_side_encryption_configuration.this.rule).apply_server_side_encryption_by_default).sse_algorithm == "aws:kms"
    error_message = "bucket must use SSE-KMS when a key is given"
  }
  assert {
    condition     = strcontains(aws_s3_bucket_policy.this.policy, "aws:SecureTransport") && strcontains(aws_s3_bucket_policy.this.policy, "AllowCloudFrontOACRead")
    error_message = "policy must deny non-TLS and allow the CloudFront OAC"
  }
  assert {
    condition     = length(aws_s3_bucket_logging.this) == 1
    error_message = "access logging must be configured"
  }
}
