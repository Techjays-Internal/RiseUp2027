# terraform test for the artifacts module: mocked AWS, no cloud account.

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

variables {
  bucket_name = "bos-test-artifacts-000000000000"
  kms_key_arn = "arn:aws:kms:us-east-1:000000000000:key/00000000-0000-0000-0000-000000000000"
  region      = "us-east-1"
}

run "private_encrypted_versioned_disposable" {
  command = plan

  assert {
    condition     = aws_s3_bucket_public_access_block.this.block_public_acls && aws_s3_bucket_public_access_block.this.restrict_public_buckets
    error_message = "The bucket must block all public access."
  }
  assert {
    condition     = one(aws_s3_bucket_server_side_encryption_configuration.this.rule).apply_server_side_encryption_by_default[0].sse_algorithm == "aws:kms"
    error_message = "Bundles must be encrypted with KMS."
  }
  assert {
    condition     = aws_s3_bucket.this.force_destroy
    error_message = "Teardown must be able to remove the bucket with its bundles in one step."
  }
  assert {
    condition     = aws_s3_bucket_versioning.this.versioning_configuration[0].status == "Enabled"
    error_message = "Versioning must be on."
  }
}

run "refuses_unscoped_name" {
  command = plan
  variables {
    bucket_name = "my-bucket"
  }
  expect_failures = [var.bucket_name]
}
