# One-time per sandbox account: the remote-state bucket (native S3 lock file) and the
# artifacts bucket (code bundles, LoRA adapters, raw results on their way back to the repo).
# Both outlive the GPU stack, so `make down` never deletes a trained adapter.
# This root keeps local state (gitignored): it only creates the bucket that holds everyone else's.

terraform {
  required_version = ">= 1.11.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "aws_account_id" {
  description = "The sandbox account. The provider refuses to run anywhere else."
  type        = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id)) && var.aws_account_id != "851725643801"
    error_message = "Must be a 12-digit sandbox account ID, never BOS production."
  }
}

variable "region" {
  description = "Region for both buckets."
  type        = string
  default     = "us-east-1"
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.aws_account_id]
  default_tags {
    tags = {
      project    = "bos"
      component  = "llm-serving"
      managed-by = "terraform"
      program    = "rise-up-2027"
      week       = "2"
    }
  }
}

locals {
  buckets = {
    state     = "bos-llm-tfstate-${var.aws_account_id}-${var.region}"
    artifacts = "bos-llm-artifacts-${var.aws_account_id}-${var.region}"
  }
}

resource "aws_s3_bucket" "this" {
  for_each = local.buckets
  bucket   = each.value
}

resource "aws_s3_bucket_versioning" "this" {
  for_each = aws_s3_bucket.this
  bucket   = each.value.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  for_each = aws_s3_bucket.this
  bucket   = each.value.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "this" {
  for_each                = aws_s3_bucket.this
  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "this" {
  for_each = aws_s3_bucket.this
  bucket   = each.value.id
  rule {
    id     = "expire-old-versions"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

data "aws_iam_policy_document" "tls_only" {
  for_each = aws_s3_bucket.this
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [each.value.arn, "${each.value.arn}/*"]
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

resource "aws_s3_bucket_policy" "this" {
  for_each = aws_s3_bucket.this
  bucket   = each.value.id
  policy   = data.aws_iam_policy_document.tls_only[each.key].json
}

output "state_bucket" {
  value = aws_s3_bucket.this["state"].id
}

output "artifact_bucket" {
  value = aws_s3_bucket.this["artifacts"].id
}
