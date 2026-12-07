variable "name" {
  description = "Name prefix for the VPC and its parts, for example bos-dev."
  type        = string
}

variable "cidr" {
  description = "VPC CIDR. The public subnet takes the first /20 of it (for a /16)."
  type        = string
  default     = "10.40.0.0/16"

  validation {
    condition     = can(cidrhost(var.cidr, 0))
    error_message = "cidr must be a valid IPv4 CIDR."
  }
}

variable "availability_zone" {
  description = "AZ for the subnet, for example us-east-1a. Required: picking \"the first available AZ\" can change between plans and would replace the subnet and the host on it (found by checkov CKV_AWS_394)."
  type        = string
}

variable "flow_logs" {
  description = "Log rejected traffic to CloudWatch. Cheap, and it shows who probes the host."
  type        = bool
  default     = true
}

variable "flow_log_retention_days" {
  description = "Days to keep flow logs."
  type        = number
  default     = 30
}

variable "tags" {
  description = "Tags for every resource, merged over the provider's default_tags."
  type        = map(string)
  default     = {}
}
