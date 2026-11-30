# How the pipeline signs in to AWS: GitHub OIDC, no stored keys (as today's server-ops and dev-ops workflows do).
#
#   bos-tf-plan          read-only, trusted from the plan branch; can read state and take the state lock
#   bos-<env>-tf-apply   trusted only from the GitHub environment "bos-<env>", whose required reviewers are the human
#                        approval gate: GitHub issues the token only after someone approves the run
#   bos-workload-boundary  permissions boundary every role the pipeline creates must carry, so the apply role can
#                        never mint itself a more powerful role
#
# Applied once from bootstrap/ with an administrator's sandbox credentials; never by the pipeline itself.

data "aws_partition" "current" {}
data "aws_region" "current" {}

locals {
  partition     = data.aws_partition.current.partition
  region        = data.aws_region.current.region
  iam_arn       = "arn:${local.partition}:iam::${var.account_id}"
  oidc_provider = var.create_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : var.existing_oidc_provider_arn
  bucket_arn    = "arn:${local.partition}:s3:::${var.state_bucket_name}"
  envs          = toset(var.environments)
}

resource "aws_iam_openid_connect_provider" "github" {
  count = var.create_oidc_provider ? 1 : 0

  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]

  tags = var.tags
}

# ---------- the boundary every pipeline-created role carries ----------

data "aws_iam_policy_document" "boundary" {
  #checkov:skip=CKV_AWS_108:A permissions boundary is an upper limit, intersected with each role's own scoped policy; it grants nothing alone.
  #checkov:skip=CKV_AWS_109:Same: boundary, not a grant. The roles' own policies are resource-scoped.
  #checkov:skip=CKV_AWS_111:Same: boundary, not a grant.
  #checkov:skip=CKV_AWS_356:Same: boundary, not a grant. The SSM agent and DLM actions it allows have no resource-level permissions.

  # Parameters: only BOS sandbox prefixes, never another path. (CKV_BOS_3 caught the first draft, which allowed ssm:*.)
  statement {
    sid       = "ReadBosParametersOnly"
    actions   = ["ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath"]
    resources = ["arn:${local.partition}:ssm:${local.region}:${var.account_id}:parameter/bos-*"]
  }

  statement {
    sid = "WhatBosWorkloadsDo"
    actions = [
      # SSM agent (Session Manager, Run Command) and the deploy role's commands
      "ssm:UpdateInstanceInformation", "ssm:ListAssociations", "ssm:ListInstanceAssociations",
      "ssm:DescribeAssociation", "ssm:GetDocument", "ssm:DescribeDocument", "ssm:UpdateAssociationStatus",
      "ssm:UpdateInstanceAssociationStatus", "ssm:PutInventory", "ssm:PutComplianceItems",
      "ssm:SendCommand", "ssm:GetCommandInvocation", "ssm:ListCommandInvocations", "ssm:DescribeInstanceInformation",
      "ssmmessages:*", "ec2messages:*",
      "ec2:Describe*", "ec2:StartInstances", "ec2:StopInstances",
      "ec2:CreateSnapshot", "ec2:CreateSnapshots", "ec2:DeleteSnapshot", "ec2:CreateTags", # DLM
      "kms:Decrypt", "kms:DescribeKey", "kms:GenerateDataKey*",
      "logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams", "logs:DescribeLogGroups",
      "cloudwatch:PutMetricData", "sns:Publish",
      "s3:GetObject", "s3:GetEncryptionConfiguration", # SSM agent documents and updates
    ]
    resources = ["*"]
  }

  statement {
    sid       = "NeverIdentityOrAccount"
    effect    = "Deny"
    actions   = ["iam:*", "organizations:*", "account:*", "sts:AssumeRole"]
    resources = ["*"]
  }
}

resource "aws_iam_policy" "boundary" {
  name        = "bos-workload-boundary"
  description = "Upper bound for every role the BOS pipeline creates (hosts, DLM, scheduler, flow logs, deploy)"
  policy      = data.aws_iam_policy_document.boundary.json

  tags = var.tags
}

# ---------- plan role (read-only) ----------

data "aws_iam_policy_document" "plan_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.oidc_provider]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repository}:ref:refs/heads/${var.plan_branch}"]
    }
  }
}

resource "aws_iam_role" "plan" {
  name                 = "bos-tf-plan"
  description          = "Terraform plan for BOS environments: read-only, plus the state lock"
  assume_role_policy   = data.aws_iam_policy_document.plan_trust.json
  max_session_duration = 3600

  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "plan_read_only" {
  role       = aws_iam_role.plan.name
  policy_arn = "arn:${local.partition}:iam::aws:policy/ReadOnlyAccess"
}

data "aws_iam_policy_document" "plan_extra" {
  statement {
    sid       = "ListState"
    actions   = ["s3:ListBucket"]
    resources = [local.bucket_arn]
  }

  statement {
    sid       = "ReadStateAndTakeTheLock"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${local.bucket_arn}/envs/*"]
  }

  # Refreshing a SecureString reads it with decryption. Only through SSM, only BOS keys.
  statement {
    sid       = "DecryptBosParametersThroughSsm"
    actions   = ["kms:Decrypt"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${local.region}.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Project"
      values   = ["bos-v1.5"]
    }
  }
}

resource "aws_iam_role_policy" "plan_extra" {
  name   = "state-and-decrypt"
  role   = aws_iam_role.plan.id
  policy = data.aws_iam_policy_document.plan_extra.json
}

# ---------- apply role, one per environment ----------

data "aws_iam_policy_document" "apply_trust" {
  for_each = local.envs

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.oidc_provider]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repository}:environment:bos-${each.key}"]
    }
  }
}

data "aws_iam_policy_document" "apply" {
  #checkov:skip=CKV_AWS_356:Describe/List reads, ec2:* pinned to one region and dlm:* have no usable resource-level scoping; each such statement says why. Everything else is scoped to bos-<env>-* names, the /bos-<env>/ prefix or Environment-tagged keys.
  for_each = local.envs

  statement {
    sid       = "StateOfThisEnvironment"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${local.bucket_arn}/envs/${each.key}/*"]
  }

  statement {
    sid       = "ListState"
    actions   = ["s3:ListBucket"]
    resources = [local.bucket_arn]
  }

  statement {
    sid       = "Identity"
    actions   = ["sts:GetCallerIdentity", "ec2:Describe*", "iam:Get*", "iam:List*", "kms:List*", "kms:Describe*", "tag:GetResources"]
    resources = ["*"]
  }

  # EC2 has few resource-level conditions that work for every Create call; pinning the region is the honest limit.
  statement {
    sid       = "Ec2InTheSandboxRegion"
    actions   = ["ec2:*"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = [local.region]
    }
  }

  statement {
    sid       = "CreateOwnRolesOnlyWithTheBoundary"
    actions   = ["iam:CreateRole", "iam:PutRolePermissionsBoundary"]
    resources = ["${local.iam_arn}:role/bos-${each.key}-*"]
    condition {
      test     = "StringEquals"
      variable = "iam:PermissionsBoundary"
      values   = [aws_iam_policy.boundary.arn]
    }
  }

  statement {
    sid = "ManageOwnRoles"
    actions = [
      "iam:DeleteRole", "iam:TagRole", "iam:UntagRole", "iam:UpdateRole", "iam:UpdateRoleDescription",
      "iam:PutRolePolicy", "iam:DeleteRolePolicy",
      "iam:CreateInstanceProfile", "iam:DeleteInstanceProfile", "iam:TagInstanceProfile",
      "iam:AddRoleToInstanceProfile", "iam:RemoveRoleFromInstanceProfile",
    ]
    resources = [
      "${local.iam_arn}:role/bos-${each.key}-*",
      "${local.iam_arn}:instance-profile/bos-${each.key}-*",
    ]
  }

  statement {
    sid       = "AttachOnlyTheTwoAwsPoliciesBosUses"
    actions   = ["iam:AttachRolePolicy", "iam:DetachRolePolicy"]
    resources = ["${local.iam_arn}:role/bos-${each.key}-*"]
    condition {
      test     = "ArnEquals"
      variable = "iam:PolicyARN"
      values = [
        "arn:${local.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore",
        "arn:${local.partition}:iam::aws:policy/service-role/AWSDataLifecycleManagerServiceRole",
      ]
    }
  }

  statement {
    sid       = "PassOwnRolesToTheirServices"
    actions   = ["iam:PassRole"]
    resources = ["${local.iam_arn}:role/bos-${each.key}-*"]
    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ec2.amazonaws.com", "scheduler.amazonaws.com", "dlm.amazonaws.com", "vpc-flow-logs.amazonaws.com"]
    }
  }

  statement {
    sid    = "ThisEnvironmentsParameters"
    effect = "Allow"
    actions = [
      "ssm:PutParameter", "ssm:DeleteParameter", "ssm:GetParameter", "ssm:GetParameters",
      "ssm:AddTagsToResource", "ssm:RemoveTagsFromResource", "ssm:ListTagsForResource",
    ]
    resources = ["arn:${local.partition}:ssm:${local.region}:${var.account_id}:parameter/bos-${each.key}/*"]
  }

  statement {
    sid       = "PublicAmiParameters"
    actions   = ["ssm:GetParameter", "ssm:GetParameters"]
    resources = ["arn:${local.partition}:ssm:${local.region}::parameter/aws/service/*"]
  }

  statement {
    sid       = "DescribeParameters"
    actions   = ["ssm:DescribeParameters"]
    resources = ["*"]
  }

  statement {
    sid       = "CreateKeysTaggedForThisEnvironment"
    actions   = ["kms:CreateKey", "kms:TagResource"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/Environment"
      values   = [each.key]
    }
  }

  statement {
    sid       = "UseAndRetireThisEnvironmentsKeys"
    actions   = ["kms:*"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Environment"
      values   = [each.key]
    }
  }

  statement {
    sid       = "ThisEnvironmentsKeyAlias"
    actions   = ["kms:CreateAlias", "kms:DeleteAlias", "kms:UpdateAlias"]
    resources = ["arn:${local.partition}:kms:${local.region}:${var.account_id}:alias/bos-${each.key}"]
  }

  statement {
    sid     = "ThisEnvironmentsObservability"
    actions = ["logs:*", "cloudwatch:*", "sns:*", "budgets:*", "scheduler:*"]
    resources = [
      "arn:${local.partition}:logs:${local.region}:${var.account_id}:log-group:/bos/bos-${each.key}/*",
      "arn:${local.partition}:cloudwatch:${local.region}:${var.account_id}:alarm:bos-${each.key}-*",
      "arn:${local.partition}:sns:${local.region}:${var.account_id}:bos-${each.key}-*",
      "arn:${local.partition}:budgets::${var.account_id}:budget/bos-${each.key}-*",
      "arn:${local.partition}:scheduler:${local.region}:${var.account_id}:schedule/default/bos-${each.key}-*",
    ]
  }

  statement {
    sid       = "ObservabilityReads"
    actions   = ["logs:DescribeLogGroups", "logs:ListTagsForResource", "cloudwatch:DescribeAlarms", "sns:ListTopics", "budgets:ViewBudget"]
    resources = ["*"]
  }

  statement {
    sid       = "SnapshotPolicies"
    actions   = ["dlm:*"]
    resources = ["*"] # dlm:CreateLifecyclePolicy has no resource-level permissions
    condition {
      test     = "StringEquals"
      variable = "aws:RequestedRegion"
      values   = [local.region]
    }
  }

  statement {
    sid       = "NeverRemoveTheBoundaryOrTouchTheBootstrap"
    effect    = "Deny"
    actions   = ["iam:DeleteRolePermissionsBoundary", "iam:CreatePolicyVersion", "iam:DeletePolicy", "iam:SetDefaultPolicyVersion"]
    resources = ["*"]
  }
}

resource "aws_iam_role" "apply" {
  for_each = local.envs

  name                 = "bos-${each.key}-tf-apply"
  description          = "Terraform apply for BOS ${each.key}: runs only after a reviewer approves the GitHub environment bos-${each.key}"
  assume_role_policy   = data.aws_iam_policy_document.apply_trust[each.key].json
  max_session_duration = 3600

  tags = merge(var.tags, { Environment = each.key })
}

resource "aws_iam_role_policy" "apply" {
  for_each = local.envs

  name   = "manage-bos-${each.key}"
  role   = aws_iam_role.apply[each.key].id
  policy = data.aws_iam_policy_document.apply[each.key].json
}
