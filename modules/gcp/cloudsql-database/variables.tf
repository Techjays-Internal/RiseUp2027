variable "name" {
  description = "Instance name."
  type        = string
}

variable "region" {
  description = "Region. Null (default) uses the provider region."
  type        = string
  default     = null
}

variable "database_version" {
  description = "POSTGRES_<n> or MYSQL_<n>. Default POSTGRES_18 (newest supported by the local emulator)."
  type        = string
  default     = "POSTGRES_18"
  validation {
    condition     = can(regex("^(POSTGRES|MYSQL)_", var.database_version))
    error_message = "database_version must be POSTGRES_* or MYSQL_*."
  }
}

variable "tier" {
  description = "Machine tier."
  type        = string
  default     = "db-custom-1-3840"
}

variable "high_availability" {
  description = "Regional (HA) instance (production)."
  type        = bool
  default     = false
}

variable "database" {
  description = "Initial database name."
  type        = string
}

variable "username" {
  description = "Application user name."
  type        = string
  default     = "app"
}

variable "private_network" {
  description = "VPC self link for private IP (module vpc-network output network_self_link, with private_service_access). Null on the local emulator."
  type        = string
  default     = null
}

variable "backup_retention_count" {
  description = "Number of automated backups kept."
  type        = number
  default     = 7
}

variable "database_flags" {
  description = "Extra database flags (merged over the secure defaults)."
  type        = map(string)
  default     = {}
}

variable "kms_key_name" {
  description = "Optional CMEK crypto key (module kms-key output key_name)."
  type        = string
  default     = null
}

variable "deletion_protection" {
  description = "Protect the instance from deletion. Keep true outside development."
  type        = bool
  default     = true
}

variable "project" {
  description = "Project ID. Defaults to the provider project."
  type        = string
  default     = null
}

variable "labels" {
  description = "Labels applied to every resource that supports them."
  type        = map(string)
  default     = {}
}
