variable "project_id" {
  description = "GCP project for the instance."
  type        = string
}

variable "name" {
  description = "Instance name."
  type        = string
}

variable "region" {
  description = "Instance region."
  type        = string
}

variable "network_id" {
  description = "VPC network ID with private services access already set up."
  type        = string
}

variable "database_version" {
  description = "Postgres version, for example POSTGRES_16."
  type        = string
  default     = "POSTGRES_16"
}

variable "tier" {
  description = "Machine tier. db-f1-micro and db-g1-small are shared-core and only fit dev."
  type        = string
  default     = "db-g1-small"
}

variable "disk_size_gb" {
  description = "Starting disk size; it grows automatically."
  type        = number
  default     = 10
}

variable "high_availability" {
  description = "Regional (HA) instead of zonal. Doubles the instance cost."
  type        = bool
  default     = false
}

variable "deletion_protection" {
  description = "Block deletion through Terraform and the API. Keep true outside throwaway environments."
  type        = bool
  default     = true
}

variable "backup_start_time" {
  description = "Daily backup start, HH:MM in UTC."
  type        = string
  default     = "20:00"
}

variable "backups_retained" {
  description = "Number of daily backups kept."
  type        = number
  default     = 7
}

variable "point_in_time_recovery" {
  description = "Keep transaction logs for point-in-time recovery."
  type        = bool
  default     = true
}

variable "database_name" {
  description = "Application database name."
  type        = string
}

variable "user_name" {
  description = "Application database user."
  type        = string
}

variable "password_version" {
  description = "Increase by one to generate and store a new password."
  type        = number
  default     = 1
}

variable "labels" {
  description = "Labels applied to the instance and secret."
  type        = map(string)
  default     = {}
}
