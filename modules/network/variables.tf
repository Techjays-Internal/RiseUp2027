variable "name" {
  description = "Name prefix for every resource, for example \"bos-dev\"."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,30}$", var.name))
    error_message = "The name must be 3-31 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "cidr_block" {
  description = "IPv4 CIDR of the VPC."
  type        = string
  default     = "10.40.0.0/16"

  validation {
    condition     = can(cidrhost(var.cidr_block, 0))
    error_message = "The cidr_block must be a valid IPv4 CIDR."
  }
}

variable "availability_zones" {
  description = "AZs for the public subnets, one subnet each. Passed in, not looked up, so a plan needs no AWS call."
  type        = list(string)

  validation {
    condition     = length(var.availability_zones) >= 1 && length(var.availability_zones) <= 3
    error_message = "Give 1 to 3 availability zones."
  }
}

variable "enable_flow_logs" {
  description = "Send VPC flow logs to CloudWatch Logs."
  type        = bool
  default     = true
}

variable "flow_log_retention_days" {
  description = "How long flow logs are kept, in days."
  type        = number
  default     = 30
}

variable "kms_key_arn" {
  description = "KMS key for the flow log group. Null: CloudWatch's own encryption."
  type        = string
  default     = null
}

variable "permissions_boundary_arn" {
  description = "Permissions boundary for the IAM role this module creates (the flow log role). Null: none."
  type        = string
  default     = null
}

variable "tags" {
  description = "Extra tags for every resource. The provider's default_tags carry the standard ones."
  type        = map(string)
  default     = {}
}
