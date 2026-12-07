# staging: production-shaped. Zone-redundant network, database and tasks; protected from deletion.
module "app" {
  source = "../_reference-app"

  app             = var.app
  environment     = "staging"
  image           = var.image
  allowed_cidrs   = var.allowed_cidrs
  certificate_arn = var.certificate_arn

  # Network: three zones, one NAT gateway per zone
  az_count           = 3
  nat_gateway_per_az = true

  # Load balancer: deletion protection on; set alb_access_logs_bucket for access logs
  alb_deletion_protection = true
  alb_access_logs_bucket  = var.alb_access_logs_bucket

  # Service: two tasks spread across zones, longer log retention
  desired_count      = 2
  task_cpu           = 512
  task_memory        = 1024
  log_retention_days = 90

  # Database: Multi-AZ standby, deletion protection (final snapshot kept), a week of backups
  db_instance_class        = "db.t4g.small"
  db_allocated_storage     = 50
  db_multi_az              = true
  db_deletion_protection   = true
  db_backup_retention_days = 7

  # Keys and secrets: recoverable after deletion
  kms_deletion_window_days     = 30
  secrets_recovery_window_days = 7
}
