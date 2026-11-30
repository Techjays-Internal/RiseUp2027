variable "name" {
  description = "Key alias without the alias/ prefix, for example \"bos-dev\"."
  type        = string
}

variable "account_id" {
  description = "AWS account that owns the key (the environment's sandbox account). Passed in from the root, never hard-coded."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "The account_id must be 12 digits."
  }
}

variable "description" {
  description = "What the key protects."
  type        = string
  default     = "BOS environment key: SSM SecureStrings, logs and alarm notifications."
}

variable "deletion_window_in_days" {
  description = "Waiting period before a deleted key is gone: 7 in sandboxes, 30 in production."
  type        = number
  default     = 30

  validation {
    condition     = var.deletion_window_in_days >= 7 && var.deletion_window_in_days <= 30
    error_message = "The deletion_window_in_days must be 7 to 30."
  }
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
