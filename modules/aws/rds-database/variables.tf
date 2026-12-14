variable "name" {
  description = "DB instance identifier."
  type        = string
}
variable "engine" {
  description = "postgres | mysql | mariadb"
  type        = string
  default     = "postgres"
  validation {
    condition     = contains(["postgres", "mysql", "mariadb"], var.engine)
    error_message = "engine must be postgres, mysql or mariadb."
  }
}
variable "engine_version" {
  description = "Major version, e.g. \"19\" for PostgreSQL. Use the newest the target supports."
  type        = string
}
variable "instance_class" {
  description = "Instance class."
  type        = string
  default     = "db.t4g.micro"
}
variable "allocated_storage" {
  description = "Storage in GiB."
  type        = number
  default     = 20
}
variable "db_name" {
  description = "Initial database name."
  type        = string
}
variable "username" {
  description = "Master username."
  type        = string
  default     = "app"
}
variable "subnet_ids" {
  description = "Private subnets (module network output subnet_ids)."
  type        = list(string)
}
variable "security_group_ids" {
  description = "Security groups (module network output security_group_id)."
  type        = list(string)
}
variable "backup_retention_days" {
  description = "Automated backup retention."
  type        = number
  default     = 7
}
variable "multi_az" {
  description = "Multi-AZ standby (production)."
  type        = bool
  default     = false
}
variable "deletion_protection" {
  description = "Protect against deletion. Default true (safe by default); set false explicitly for disposable dev databases."
  type        = bool
  default     = true
}
variable "skip_final_snapshot" {
  description = "Skip the final snapshot on destroy. Default null = follow deletion protection (no snapshot once protection is off, which is how infra-pilot's approved destroy and dev databases work); set false to always take a <name>-final snapshot, true to never take one."
  type        = bool
  default     = null
}
variable "monitoring_interval" {
  description = "Enhanced monitoring interval in seconds (0 disables)."
  type        = number
  default     = 60
}
variable "kms_key_arn" {
  description = "Optional KMS key for storage encryption."
  type        = string
  default     = null
}
variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
