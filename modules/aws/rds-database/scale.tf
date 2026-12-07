# Read replicas (only when read_replica_count > 0). They copy the primary's protections: private,
# encrypted with the same key, IAM authentication, log exports, Performance Insights and enhanced
# monitoring. Replicas take their storage, engine version and backups from the primary.
resource "aws_db_instance" "replica" {
  count                                 = var.read_replica_count
  identifier                            = "${var.name}-replica-${count.index + 1}"
  replicate_source_db                   = aws_db_instance.this.identifier
  instance_class                        = coalesce(var.replica_instance_class, var.instance_class)
  max_allocated_storage                 = var.max_allocated_storage
  storage_type                          = var.storage_type
  vpc_security_group_ids                = var.security_group_ids
  publicly_accessible                   = false
  storage_encrypted                     = true
  kms_key_id                            = var.kms_key_arn
  iam_database_authentication_enabled   = var.engine != "mariadb"
  multi_az                              = var.multi_az
  deletion_protection                   = var.deletion_protection
  skip_final_snapshot                   = true
  auto_minor_version_upgrade            = true
  copy_tags_to_snapshot                 = true
  enabled_cloudwatch_logs_exports       = local.log_exports[var.engine]
  performance_insights_enabled          = true
  performance_insights_kms_key_id       = var.kms_key_arn
  performance_insights_retention_period = var.performance_insights_retention_days
  monitoring_interval                   = var.monitoring_interval
  monitoring_role_arn                   = var.monitoring_interval > 0 ? aws_iam_role.monitoring[0].arn : null
  tags                                  = var.tags
}
