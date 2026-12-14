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
    name = "agd-dynamodb-table"
  }
}

run "table" {
  variables {
    name                     = "agd-sessions"
    hash_key                 = "pk"
    range_key                = "sk"
    ttl_attribute            = "expires_at"
    kms_key_arn              = run.kms.key_arn
    global_secondary_indexes = [{ name = "by-user", hash_key = "user_id" }]
    deletion_protection      = false # explicit (default became true, OPS-04): the test applies and destroys
  }
  assert {
    condition     = output.table_name == "agd-sessions" && aws_dynamodb_table.this.billing_mode == "PAY_PER_REQUEST"
    error_message = "on-demand table expected"
  }
  assert {
    condition     = aws_dynamodb_table.this.point_in_time_recovery[0].enabled
    error_message = "point-in-time recovery must be on"
  }
  assert {
    condition     = aws_dynamodb_table.this.server_side_encryption[0].kms_key_arn == run.kms.key_arn
    error_message = "table must use the customer-managed key"
  }
  assert {
    condition     = length(aws_dynamodb_table.this.attribute) == 3 && length(aws_dynamodb_table.this.global_secondary_index) == 1
    error_message = "keys and GSI attributes expected"
  }
}
