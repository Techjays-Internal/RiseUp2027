data "aws_region" "current" {}
data "aws_partition" "current" {}
data "aws_caller_identity" "current" {}

# One OIDC provider per account. Create it here only if the account has none yet.
resource "aws_iam_openid_connect_provider" "github" {
  count          = var.create_oidc_provider ? 1 : 0
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
  tags           = var.tags
}

locals {
  oidc_arn = var.create_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : "arn:${data.aws_partition.current.partition}:iam::${data.aws_caller_identity.current.account_id}:oidc-provider/token.actions.githubusercontent.com"
}

# Trust exactly one GitHub identity (repo + branch or environment), never a wildcard:
# the same shape as BOS's salesops-v15-github-ops trust today (deploy/aws/iam/).
data "aws_iam_policy_document" "trust" {
  #checkov:skip=CKV_AWS_358:Accepted by the lead 2026-12-02 (policy/EXCEPTIONS.md): the subject is a variable whose validation refuses wildcards.
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.oidc_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = [var.github_subject]
    }
  }
}

resource "aws_iam_role" "deploy" {
  name                 = "${var.name}-github-deploy"
  assume_role_policy   = data.aws_iam_policy_document.trust.json
  max_session_duration = 3600
  tags                 = var.tags
}

# Run commands on this one host, read their results, start it if stopped. Nothing else.
data "aws_iam_policy_document" "deploy" {
  statement {
    sid     = "RunOnThisHostOnly"
    actions = ["ssm:SendCommand"]
    resources = [
      var.instance_arn,
      "arn:${data.aws_partition.current.partition}:ssm:${data.aws_region.current.region}::document/AWS-RunShellScript",
    ]
  }
  statement {
    sid       = "ReadCommandResults"
    actions   = ["ssm:GetCommandInvocation", "ssm:DescribeInstanceInformation", "ec2:DescribeInstances"]
    resources = ["*"]
  }
  dynamic "statement" {
    for_each = var.allow_start ? [1] : []
    content {
      sid       = "StartIfStopped"
      actions   = ["ec2:StartInstances"]
      resources = [var.instance_arn]
    }
  }
}

resource "aws_iam_role_policy" "deploy" {
  name   = "deploy-one-host"
  role   = aws_iam_role.deploy.id
  policy = data.aws_iam_policy_document.deploy.json
}
