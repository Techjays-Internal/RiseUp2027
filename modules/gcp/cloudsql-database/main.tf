# Cloud SQL (PostgreSQL or MySQL): private IP when a network is given, SSL-only connections,
# backups with point-in-time recovery, audit-friendly flags, CMEK, password in Secret Manager.
locals {
  is_postgres = startswith(var.database_version, "POSTGRES")
  postgres_flags = {
    log_checkpoints            = "on"
    log_connections            = "on"
    log_disconnections         = "on"
    log_lock_waits             = "on"
    log_min_messages           = "error"
    log_min_error_statement    = "error"
    log_statement              = "ddl"
    log_hostname               = "on"
    log_temp_files             = "0"
    log_min_duration_statement = "-1"
    "cloudsql.enable_pgaudit"  = "on"
  }
  mysql_flags = {
    local_infile       = "off"
    skip_show_database = "on"
  }
  flags = merge(local.is_postgres ? local.postgres_flags : local.mysql_flags, var.database_flags)
}

resource "random_password" "this" {
  length  = 32
  special = false
}

resource "google_sql_database_instance" "this" {
  name                = var.name
  project             = var.project
  region              = local.region
  database_version    = var.database_version
  encryption_key_name = var.kms_key_name
  deletion_protection = var.deletion_protection

  settings {
    tier              = var.tier
    availability_type = var.high_availability ? "REGIONAL" : "ZONAL"
    disk_type         = "PD_SSD"
    disk_autoresize   = true
    user_labels       = var.labels

    ip_configuration {
      # Private IP only when a network is given. Without one (local emulator) a public IP is
      # assigned with NO authorized networks, so it is unreachable from the internet.
      ipv4_enabled    = var.private_network == null
      private_network = var.private_network
      ssl_mode        = "ENCRYPTED_ONLY"
    }

    backup_configuration {
      enabled                        = true
      start_time                     = "03:00"
      point_in_time_recovery_enabled = local.is_postgres
      binary_log_enabled             = local.is_postgres ? null : true
      backup_retention_settings {
        retained_backups = var.backup_retention_count
      }
    }

    insights_config {
      query_insights_enabled = true
    }

    dynamic "database_flags" {
      for_each = local.flags
      content {
        name  = database_flags.key
        value = database_flags.value
      }
    }
  }
}

resource "google_sql_database" "this" {
  name     = var.database
  project  = var.project
  instance = google_sql_database_instance.this.name
}

resource "google_sql_user" "this" {
  name     = var.username
  project  = var.project
  instance = google_sql_database_instance.this.name
  password = random_password.this.result
}

resource "google_secret_manager_secret" "password" {
  secret_id = "${var.name}-db-password"
  project   = var.project
  labels    = var.labels

  replication {
    user_managed {
      replicas {
        location = local.region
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

resource "google_secret_manager_secret_version" "password" {
  secret      = google_secret_manager_secret.password.id
  secret_data = random_password.this.result
}
