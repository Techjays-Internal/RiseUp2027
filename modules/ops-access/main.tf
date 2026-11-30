# The role a GitHub workflow assumes (OIDC, no stored keys) to deploy BOS onto one host. The same shape as today's
# deploy/aws/iam/salesops-dev-github-ops-*.json: SendCommand with AWS-RunShellScript on this instance only, start it,
# read results. Differences: the trust is pinned to a GitHub *environment* rather than a branch, so the environment's
# required reviewers approve every run, and the account, region and instance come from inputs instead of being typed in.

data "aws_partition" "current" {}
data "aws_region" "current" {}

data "aws_iam_policy_document" "trust" {
  statement {
    sid     = "GitHubEnvironmentOnly"
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [var.oidc_provider_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repository}:environment:${var.github_environment}"]
    }
  }
}

resource "aws_iam_role" "ops" {
  name                 = "${var.name}-github-ops"
  description          = "GitHub workflow deploys BOS onto ${var.name}-host only"
  assume_role_policy   = data.aws_iam_policy_document.trust.json
  permissions_boundary = var.permissions_boundary_arn
  max_session_duration = 3600

  tags = var.tags
}

data "aws_iam_policy_document" "ops" {
  statement {
    sid     = "RunShellOnThisHostOnly"
    actions = ["ssm:SendCommand"]
    resources = [
      var.instance_arn,
      "arn:${data.aws_partition.current.partition}:ssm:${data.aws_region.current.region}::document/AWS-RunShellScript",
    ]
  }

  statement {
    sid       = "StartThisHostOnly"
    actions   = ["ec2:StartInstances"]
    resources = [var.instance_arn]
  }

  statement {
    sid       = "ReadStateAndCommandResults"
    actions   = ["ssm:GetCommandInvocation", "ssm:ListCommandInvocations", "ssm:DescribeInstanceInformation", "ec2:DescribeInstances"]
    resources = ["*"] # these actions do not support resource-level permissions
  }
}

resource "aws_iam_role_policy" "ops" {
  name   = "deploy-onto-host"
  role   = aws_iam_role.ops.id
  policy = data.aws_iam_policy_document.ops.json
}
