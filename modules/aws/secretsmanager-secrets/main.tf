resource "random_password" "generated" {
  for_each = var.generated
  length   = each.value.length
  special  = each.value.special
}

locals {
  values = merge(
    { for k, v in random_password.generated : k => v.result },
    var.values
  )
}

resource "aws_secretsmanager_secret" "this" {
  for_each                = toset(concat(keys(var.generated), nonsensitive(keys(var.values))))
  name                    = "${var.prefix}/${each.key}"
  kms_key_id              = var.kms_key_arn
  recovery_window_in_days = var.recovery_window_in_days
  tags                    = var.tags
}

resource "aws_secretsmanager_secret_version" "this" {
  for_each      = aws_secretsmanager_secret.this
  secret_id     = each.value.id
  secret_string = local.values[each.key]
}
