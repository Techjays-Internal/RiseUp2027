# One customer-managed key per environment. With a key per environment the dev host's role, which may decrypt only
# the dev key, cannot read staging's SecureStrings even if a parameter path were wrong.

data "aws_partition" "current" {}
data "aws_region" "current" {}

data "aws_iam_policy_document" "key" {
  #checkov:skip=CKV_AWS_109:The account-root statement is AWS's default key policy: it delegates key access to IAM. Without it the key can become unmanageable.
  #checkov:skip=CKV_AWS_111:Same default statement. In a key policy, "*" means this key only.
  #checkov:skip=CKV_AWS_356:In a key policy the resource "*" is the key itself.

  # The account administers the key through IAM, the AWS default. Without it the key could become unmanageable.
  statement {
    sid       = "AccountAdministersThroughIam"
    actions   = ["kms:*"]
    resources = ["*"]
    principals {
      type        = "AWS"
      identifiers = ["arn:${data.aws_partition.current.partition}:iam::${var.account_id}:root"]
    }
  }

  # CloudWatch Logs (flow logs), CloudWatch alarms publishing to the encrypted SNS topic, and SNS itself; calls made
  # on behalf of this account only. Gotcha: an alarm cannot publish to a topic encrypted with the AWS-managed aws/sns
  # key at all, which is why the topic uses this key.
  statement {
    sid       = "AwsServicesForThisAccount"
    actions   = ["kms:Encrypt", "kms:Decrypt", "kms:ReEncrypt*", "kms:GenerateDataKey*", "kms:DescribeKey"]
    resources = ["*"]
    principals {
      type = "Service"
      identifiers = [
        "logs.${data.aws_region.current.region}.amazonaws.com",
        "cloudwatch.amazonaws.com",
        "sns.amazonaws.com",
        "budgets.amazonaws.com",
      ]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.account_id]
    }
  }
}

resource "aws_kms_key" "this" {
  description             = var.description
  enable_key_rotation     = true
  deletion_window_in_days = var.deletion_window_in_days
  policy                  = data.aws_iam_policy_document.key.json

  tags = merge(var.tags, { Name = var.name })
}

resource "aws_kms_alias" "this" {
  name          = "alias/${var.name}"
  target_key_id = aws_kms_key.this.key_id
}
