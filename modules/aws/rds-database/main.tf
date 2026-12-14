locals {
  # null keeps the original coupling: a database without deletion protection is destroyed without a snapshot.
  skip_final_snapshot = var.skip_final_snapshot == null ? !var.deletion_protection : var.skip_final_snapshot
  port                = var.engine == "postgres" ? 5432 : 3306
  scheme              = var.engine == "postgres" ? "postgresql" : "mysql"
  log_exports = {
    postgres = ["postgresql", "upgrade"]
    mysql    = ["error", "general", "slowquery"]
    mariadb  = ["error", "general", "slowquery"]
  }
}

resource "random_password" "master" {
  length  = 32
  special = false
}

resource "aws_db_subnet_group" "this" {
  name       = "${var.name}-db"
  subnet_ids = var.subnet_ids
  tags       = var.tags
}

resource "aws_db_instance" "this" {
  identifier                            = var.name
  engine                                = var.engine
  engine_version                        = var.engine_version
  instance_class                        = var.instance_class
  allocated_storage                     = var.allocated_storage
  max_allocated_storage                 = var.max_allocated_storage
  storage_type                          = var.storage_type
  db_name                               = var.db_name
  username                              = var.username
  password                              = random_password.master.result
  db_subnet_group_name                  = aws_db_subnet_group.this.name
  vpc_security_group_ids                = var.security_group_ids
  publicly_accessible                   = false
  storage_encrypted                     = true
  kms_key_id                            = var.kms_key_arn
  iam_database_authentication_enabled   = var.engine != "mariadb"
  backup_retention_period               = var.backup_retention_days
  multi_az                              = var.multi_az
  deletion_protection                   = var.deletion_protection
  skip_final_snapshot                   = local.skip_final_snapshot
  final_snapshot_identifier             = local.skip_final_snapshot ? null : "${var.name}-final"
  auto_minor_version_upgrade            = true
  copy_tags_to_snapshot                 = true
  enabled_cloudwatch_logs_exports       = local.log_exports[var.engine]
  performance_insights_enabled          = true
  performance_insights_kms_key_id       = var.kms_key_arn
  performance_insights_retention_period = var.performance_insights_retention_days
  monitoring_interval                   = var.monitoring_interval
  monitoring_role_arn                   = var.monitoring_interval > 0 ? aws_iam_role.monitoring[0].arn : null
  tags                                  = var.tags

  lifecycle {
    precondition {
      condition     = var.max_allocated_storage == null || try(var.max_allocated_storage > var.allocated_storage, false)
      error_message = "max_allocated_storage must be greater than allocated_storage (storage autoscaling upper limit)."
    }
  }
}

resource "aws_iam_role" "monitoring" {
  count = var.monitoring_interval > 0 ? 1 : 0
  name  = "${var.name}-rds-monitoring"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "monitoring.rds.amazonaws.com" } }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "monitoring" {
  count      = var.monitoring_interval > 0 ? 1 : 0
  role       = aws_iam_role.monitoring[0].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole"
}
