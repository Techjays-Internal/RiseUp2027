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
    name = "agd-sqs-queue"
  }
}

run "queue" {
  variables {
    name                   = "agd-orders"
    kms_key_arn            = run.kms.key_arn
    max_receive_count      = 3
    allowed_sns_topic_arns = ["arn:aws:sns:us-east-1:000000000000:agd-events"]
  }
  assert {
    condition     = endswith(output.dlq_arn, ":agd-orders-dlq")
    error_message = "dead-letter queue missing"
  }
  assert {
    condition     = jsondecode(aws_sqs_queue.this.redrive_policy).maxReceiveCount == 3
    error_message = "redrive maxReceiveCount not applied"
  }
  assert {
    condition     = aws_sqs_queue.this.kms_master_key_id == run.kms.key_arn
    error_message = "queue must use the customer-managed key"
  }
  assert {
    condition     = strcontains(aws_sqs_queue_policy.this.policy, "aws:SecureTransport") && strcontains(aws_sqs_queue_policy.this.policy, "AllowSNSPublish")
    error_message = "queue policy must deny non-TLS and allow the SNS topic"
  }
}

run "fifo" {
  state_key = "fifo"
  variables {
    name        = "agd-ledger"
    kms_key_arn = run.kms.key_arn
    fifo        = true
  }
  assert {
    condition     = endswith(output.queue_url, "agd-ledger.fifo")
    error_message = "FIFO queue must end with .fifo"
  }
}
