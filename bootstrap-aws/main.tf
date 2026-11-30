# One-time, per sandbox account: the Terraform state bucket for every BOS environment.
# Local state on purpose (a state bucket can't hold its own state); keep the
# terraform.tfstate this writes out of git (it is ignored) and back it up yourself.
#
# Locking: Terraform's native S3 lock file (backend setting use_lockfile = true), so no
# DynamoDB table is needed.

terraform {
  required_version = ">= 1.11.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.74.0"
    }
  }
}

variable "aws_account_id" {
  description = "The sandbox account. The provider refuses to run against any other account."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id)) && !contains(["851725643801"], var.aws_account_id)
    error_message = "aws_account_id must be your 12-digit sandbox account, never BOS's production account (the provider also refuses any account but this one)."
  }
}

variable "region" {
  description = "Region for the state bucket and every environment."
  type        = string
  default     = "us-east-1"
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.aws_account_id]
  default_tags {
    tags = {
      project    = "bos"
      managed-by = "terraform"
      program    = "rise-up-2027"
    }
  }
}

resource "aws_s3_bucket" "state" {
  #checkov:skip=CKV_AWS_18:Accepted by the lead 2026-12-02 (policy/EXCEPTIONS.md): no access-log bucket for sandbox state.
  #checkov:skip=CKV_AWS_144:Accepted by the lead 2026-12-02 (policy/EXCEPTIONS.md): versioning protects sandbox state; no replica.
  #checkov:skip=CKV2_AWS_62:Accepted by the lead 2026-12-02 (policy/EXCEPTIONS.md): nothing consumes state-bucket events.
  bucket = "bos-tfstate-${var.aws_account_id}-${var.region}"

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    id     = "old-state-versions"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 90
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

data "aws_iam_policy_document" "tls_only" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.state.arn, "${aws_s3_bucket.state.arn}/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "state" {
  bucket = aws_s3_bucket.state.id
  policy = data.aws_iam_policy_document.tls_only.json
}

variable "account_monthly_budget_usd" {
  description = "Alert when the whole sandbox account's monthly spend passes this. AWS budgets alert; they don't stop spending."
  type        = number
  default     = 75
}

variable "budget_emails" {
  description = "Who gets account-wide budget alerts."
  type        = list(string)
}

# The whole account, every environment: the bootcamp's total cost (each environment
# also has its own budget filtered by its env tag).
resource "aws_budgets_budget" "account" {
  name         = "riseup-sandbox-account-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.account_monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = { "50" = "ACTUAL", "80" = "ACTUAL", "100" = "ACTUAL", "100f" = "FORECASTED" }
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = tonumber(trimsuffix(notification.key, "f"))
      threshold_type             = "PERCENTAGE"
      notification_type          = notification.value
      subscriber_email_addresses = var.budget_emails
    }
  }
}

# Release bundles (BOS's run recipe and the service source snapshots) on their way to a
# host. Internal code: private, encrypted, TLS only; each host may read only its own
# <app>-<env>/ folder (aws-compose-host artifact_bucket_arn). Old bundles expire.
resource "aws_s3_bucket" "artifacts" {
  #checkov:skip=CKV_AWS_18:Accepted by the lead 2026-12-02 (policy/EXCEPTIONS.md): same reasoning as the state bucket.
  #checkov:skip=CKV_AWS_144:Accepted by the lead 2026-12-02 (policy/EXCEPTIONS.md): bundles are rebuilt from source; no replica.
  #checkov:skip=CKV2_AWS_62:Accepted by the lead 2026-12-02 (policy/EXCEPTIONS.md): nothing consumes bucket events.
  bucket = "bos-artifacts-${var.aws_account_id}-${var.region}"
}

resource "aws_s3_bucket_versioning" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "artifacts" {
  bucket                  = aws_s3_bucket.artifacts.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  rule {
    id     = "expire-old-bundles"
    status = "Enabled"
    filter {}
    expiration {
      days = 30
    }
    noncurrent_version_expiration {
      noncurrent_days = 7
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

data "aws_iam_policy_document" "artifacts_tls_only" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.artifacts.arn, "${aws_s3_bucket.artifacts.arn}/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id
  policy = data.aws_iam_policy_document.artifacts_tls_only.json
}

output "artifact_bucket" {
  description = "Put this in config.aws.env as ARTIFACT_BUCKET."
  value       = aws_s3_bucket.artifacts.bucket
}

output "state_bucket" {
  description = "Put this in config.aws.env as STATE_BUCKET."
  value       = aws_s3_bucket.state.bucket
}
