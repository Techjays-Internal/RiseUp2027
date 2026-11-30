# The environment's settings and secrets in SSM Parameter Store, under one prefix, in the shape
# deploy/aws/env-from-ssm.py reads (its REQUIRED list). Three kinds:
#   generated    random values Terraform writes through write-only arguments: never in state, plan or logs
#   placeholder  "unset" until someone else fills them (seed mints the Memory tokens); Terraform never overwrites them
#   settings     plain values such as BRAIN_MODEL
# Nothing secret is ever an input variable, so no secret can be committed in a .tfvars file.

data "aws_partition" "current" {}
data "aws_region" "current" {}

locals {
  parameter_arn_base = "arn:${data.aws_partition.current.partition}:ssm:${data.aws_region.current.region}:${var.account_id}:parameter"
}

# Letters and digits only: these values are pasted into postgresql://user:PASSWORD@host URLs by docker-compose.yml,
# where @ : / # would break the URL.
ephemeral "random_password" "generated" {
  for_each = toset(var.generated_secrets)

  length  = 40
  special = false
}

resource "aws_ssm_parameter" "generated" {
  for_each = toset(var.generated_secrets)

  name             = "${var.parameter_prefix}/${each.key}"
  type             = "SecureString"
  key_id           = var.kms_key_arn
  value_wo         = ephemeral.random_password.generated[each.key].result
  value_wo_version = var.secret_version

  tags = var.tags
}

# A Fernet key is 32 random bytes, URL-safe base64: 43 characters from [A-Za-z0-9-_] and one "=". Python's decoder
# ignores the unused low bits of the last character, so any such string decodes to exactly 32 bytes.
ephemeral "random_password" "fernet" {
  for_each = toset(var.fernet_secrets)

  length           = 43
  special          = true
  override_special = "-_"
}

resource "aws_ssm_parameter" "fernet" {
  for_each = toset(var.fernet_secrets)

  name             = "${var.parameter_prefix}/${each.key}"
  type             = "SecureString"
  key_id           = var.kms_key_arn
  value_wo         = "${ephemeral.random_password.fernet[each.key].result}="
  value_wo_version = var.secret_version

  tags = var.tags
}

resource "aws_ssm_parameter" "placeholder" {
  for_each = toset(var.placeholder_secrets)

  name   = "${var.parameter_prefix}/${each.key}"
  type   = "SecureString"
  key_id = var.kms_key_arn
  value  = "unset"

  tags = var.tags

  lifecycle {
    # Seed (or a person) sets the real value later; a later plan must never put "unset" back.
    ignore_changes = [value]
  }
}

# Settings are SecureStrings too (checkov CKV2_AWS_34). env-from-ssm.py reads with --with-decryption, so the type does
# not matter to BOS, and one encrypted type means nobody has to decide which values are "secret enough".
resource "aws_ssm_parameter" "setting" {
  for_each = var.settings

  name   = "${var.parameter_prefix}/${each.key}"
  type   = "SecureString"
  key_id = var.kms_key_arn
  value  = each.value

  tags = var.tags
}

# What the host needs: read this prefix and decrypt with this key, only through SSM. Nothing else.
data "aws_iam_policy_document" "read" {
  statement {
    sid     = "ReadThisEnvironmentsParametersOnly"
    actions = ["ssm:GetParametersByPath", "ssm:GetParameters", "ssm:GetParameter"]
    resources = [
      "${local.parameter_arn_base}${var.parameter_prefix}",
      "${local.parameter_arn_base}${var.parameter_prefix}/*",
    ]
  }

  statement {
    sid       = "DecryptThisEnvironmentsKeyThroughSsmOnly"
    actions   = ["kms:Decrypt"]
    resources = [var.kms_key_arn]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${data.aws_region.current.region}.amazonaws.com"]
    }
  }
}
