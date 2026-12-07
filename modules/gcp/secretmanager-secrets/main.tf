# Secret Manager secrets: randomly generated or provided values, CMEK, user-managed replication.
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
  keys = toset(concat(keys(var.generated), nonsensitive(keys(var.values))))
}

resource "google_secret_manager_secret" "this" {
  for_each  = local.keys
  secret_id = "${var.prefix}-${each.key}"
  project   = var.project
  labels    = var.labels

  replication {
    user_managed {
      replicas {
        location = local.location
        dynamic "customer_managed_encryption" {
          for_each = var.kms_key_name == null ? [] : [var.kms_key_name]
          content {
            kms_key_name = customer_managed_encryption.value
          }
        }
      }
    }
  }
}

resource "google_secret_manager_secret_version" "this" {
  for_each    = google_secret_manager_secret.this
  secret      = each.value.id
  secret_data = local.values[each.key]
}
