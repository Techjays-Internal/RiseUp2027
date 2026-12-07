# dev: cheapest working shape. Disposable: no deletion protection, short retention, one task.
module "app" {
  source = "../_reference-app"

  app             = var.app
  environment     = "dev"
  image           = var.image
  allowed_cidrs   = var.allowed_cidrs
  certificate_arn = var.certificate_arn

  # Network: two zones (ALB minimum), one shared NAT gateway
  az_count           = 2
  nat_gateway_per_az = false

  # Load balancer: destroyable
  alb_deletion_protection = false
  alb_access_logs_bucket  = var.alb_access_logs_bucket

  # Service: one small task
  desired_count      = 1
  task_cpu           = 256
  task_memory        = 512
  log_retention_days = 14

  # Database: single-AZ micro instance, minimum backups, no final snapshot
  db_instance_class        = "db.t4g.micro"
  db_allocated_storage     = 20
  db_multi_az              = false
  db_deletion_protection   = false
  db_backup_retention_days = 1

  # Keys and secrets: delete quickly
  kms_deletion_window_days     = 7
  secrets_recovery_window_days = 0
}
