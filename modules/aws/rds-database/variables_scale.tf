# Scaling inputs. Every default keeps the module's earlier behaviour: fixed storage, no read
# replicas, provider-default storage type and Performance Insights retention.

variable "max_allocated_storage" {
  description = "Upper limit in GiB for RDS storage autoscaling. Setting it (greater than allocated_storage) lets RDS grow storage automatically; null (default) = fixed allocated_storage."
  type        = number
  default     = null
  validation {
    condition     = var.max_allocated_storage == null || try(var.max_allocated_storage > 0, false)
    error_message = "max_allocated_storage must be a positive number of GiB."
  }
}

variable "storage_type" {
  description = "Storage type, e.g. gp3 (null = provider default)."
  type        = string
  default     = null
}

variable "performance_insights_retention_days" {
  description = "Performance Insights retention: 7 (free tier) or a multiple of 31 up to 731 (null = provider default, 7)."
  type        = number
  default     = null
}

variable "read_replica_count" {
  description = "Number of read replicas in the same region (0 = none). Each replica is encrypted, private and monitored like the primary."
  type        = number
  default     = 0
  validation {
    condition     = var.read_replica_count >= 0 && var.read_replica_count <= 5
    error_message = "read_replica_count must be between 0 and 5."
  }
}

variable "replica_instance_class" {
  description = "Instance class of the read replicas (null = instance_class)."
  type        = string
  default     = null
}
