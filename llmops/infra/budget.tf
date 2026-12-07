# Cost guardrail: an account-wide monthly budget that alerts an SNS topic (subscribe an email to it).
#
# The topic stays a plain resource rather than modules/aws/sns-topic: that module owns the topic
# policy and only allows its TLS deny statement, but AWS Budgets needs an Allow for
# budgets.amazonaws.com in the same (single) policy. Likewise, Budgets can only publish to an
# encrypted topic when the KMS key policy grants it, which the AWS-managed alias/aws/sns key and the
# modules/aws/kms-key policy do not; hence a dedicated customer-managed key here.

resource "aws_kms_key" "budget" {
  description             = "Encrypts the ${local.name} budget alert topic (usable by AWS Budgets)"
  enable_key_rotation     = true
  deletion_window_in_days = 7
  # Same shape as modules/aws/kms-key, with AWS Budgets instead of CloudWatch Logs as the service.
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AccountAdministration"
        Effect    = "Allow"
        Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root" }
        Action    = "kms:*"
        Resource  = "*"
      },
      {
        Sid       = "AllowBudgetsToPublishEncrypted"
        Effect    = "Allow"
        Principal = { Service = "budgets.amazonaws.com" }
        Action    = ["kms:GenerateDataKey*", "kms:Decrypt"]
        Resource  = "*"
        Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
      }
    ]
  })
}

resource "aws_kms_alias" "budget" {
  name          = "alias/${local.name}-budget"
  target_key_id = aws_kms_key.budget.key_id
}

resource "aws_sns_topic" "budget" {
  name              = "${local.name}-budget"
  kms_master_key_id = aws_kms_key.budget.arn
}

data "aws_iam_policy_document" "budget_topic" {
  statement {
    sid       = "AllowBudgetsPublish"
    actions   = ["SNS:Publish"]
    resources = [aws_sns_topic.budget.arn]
    principals {
      type        = "Service"
      identifiers = ["budgets.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
  # Same TLS-only statement as modules/aws/sns-topic.
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["SNS:Publish"]
    resources = [aws_sns_topic.budget.arn]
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

resource "aws_sns_topic_policy" "budget" {
  arn    = aws_sns_topic.budget.arn
  policy = data.aws_iam_policy_document.budget_topic.json
}

resource "aws_budgets_budget" "week2" {
  name         = local.name
  budget_type  = "COST"
  limit_amount = tostring(var.budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = [
      { type = "ACTUAL", threshold = 50 },
      { type = "ACTUAL", threshold = 80 },
      { type = "ACTUAL", threshold = 100 },
      { type = "FORECASTED", threshold = 100 },
    ]
    content {
      comparison_operator       = "GREATER_THAN"
      threshold                 = notification.value.threshold
      threshold_type            = "PERCENTAGE"
      notification_type         = notification.value.type
      subscriber_sns_topic_arns = [aws_sns_topic.budget.arn]
    }
  }

  depends_on = [aws_sns_topic_policy.budget, aws_kms_key.budget]
}
