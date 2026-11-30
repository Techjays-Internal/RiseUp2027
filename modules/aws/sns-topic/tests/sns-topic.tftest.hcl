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
    name = "agd-sns-topic"
  }
}

run "queue" {
  module {
    source = "../sqs-queue"
  }
  variables {
    name                   = "agd-sns-sub"
    kms_key_arn            = run.kms.key_arn
    allowed_sns_topic_arns = ["arn:aws:sns:us-east-1:000000000000:agd-events"]
  }
}

run "topic" {
  variables {
    name              = "agd-events"
    kms_key_arn       = run.kms.key_arn
    sqs_subscriptions = { orders = run.queue.queue_arn }
  }
  assert {
    condition     = endswith(output.topic_arn, ":agd-events")
    error_message = "topic ARN mismatch"
  }
  assert {
    condition     = aws_sns_topic.this.kms_master_key_id == run.kms.key_arn
    error_message = "topic must use the customer-managed key"
  }
  assert {
    condition     = length(output.subscription_arns) == 1 && aws_sns_topic_subscription.sqs["orders"].raw_message_delivery
    error_message = "SQS subscription with raw delivery expected"
  }
}
