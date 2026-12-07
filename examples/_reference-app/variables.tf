# Inputs of the reference app. Every environment difference is one of these variables:
# examples/dev and examples/staging call this module with different values and nothing else.

variable "app" {
  description = "Application name; prefix of every resource name."
  type        = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.app))
    error_message = "app must be 2-21 characters: lowercase letters, digits and hyphens, starting with a letter."
  }
}

variable "environment" {
  description = "Environment name (dev, staging, prod); used in names, tags and the secrets prefix."
  type        = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging or prod."
  }
}

variable "image" {
  description = "Container image of the web service (listens on container_port)."
  type        = string
}

variable "container_port" {
  description = "Port the web container listens on."
  type        = number
  default     = 80
}

variable "health_check_path" {
  description = "HTTP path the load balancer health check calls."
  type        = string
  default     = "/"
}

# ---- Network
variable "az_count" {
  description = "Availability zones to spread subnets (and tasks) over; taken from the provider region."
  type        = number
}

variable "nat_gateway_per_az" {
  description = "One NAT gateway per zone (zone-redundant egress) instead of one shared NAT gateway."
  type        = bool
}

# ---- Load balancer
variable "allowed_cidrs" {
  description = "Client CIDRs allowed to reach the load balancer."
  type        = list(string)
}

variable "certificate_arn" {
  description = "ACM certificate for HTTPS on the load balancer; null serves plain HTTP (dev only)."
  type        = string
  default     = null
}

variable "alb_deletion_protection" {
  description = "Protect the load balancer from deletion."
  type        = bool
}

variable "alb_access_logs_bucket" {
  description = "Existing S3 bucket (with the ELB log-delivery bucket policy, SSE-S3) for load balancer access logs; null disables them."
  type        = string
  default     = null
}

# ---- Service
variable "desired_count" {
  description = "Number of Fargate tasks. Two or more spreads tasks across availability zones."
  type        = number
}

variable "task_cpu" {
  description = "Fargate CPU units per task (256, 512, 1024, ...)."
  type        = number
}

variable "task_memory" {
  description = "Fargate memory per task in MiB, valid for task_cpu."
  type        = number
}

variable "log_retention_days" {
  description = "CloudWatch retention for service logs and VPC flow logs."
  type        = number
}

# ---- Database
variable "db_engine_version" {
  description = "PostgreSQL major version on RDS."
  type        = string
  default     = "17"
}

variable "db_instance_class" {
  description = "RDS instance class."
  type        = string
}

variable "db_allocated_storage" {
  description = "RDS storage in GiB."
  type        = number
}

variable "db_multi_az" {
  description = "Multi-AZ standby for the database."
  type        = bool
}

variable "db_deletion_protection" {
  description = "Protect the database from deletion (also keeps a final snapshot on destroy)."
  type        = bool
}

variable "db_backup_retention_days" {
  description = "Automated backup retention in days."
  type        = number
}

# ---- Keys and secrets
variable "kms_deletion_window_days" {
  description = "Waiting period before the KMS key is deleted (7-30)."
  type        = number
}

variable "secrets_recovery_window_days" {
  description = "Secrets Manager recovery window: 0 deletes immediately, 7-30 keeps deleted secrets recoverable."
  type        = number
}
