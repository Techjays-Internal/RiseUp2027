variable "budget_usd" {
  description = "Monthly account budget in USD (covers spend earlier in the month plus Week 2 headroom). Never raise it without the engineer's approval."
  type        = number
  default     = 30
  validation {
    condition     = var.budget_usd > 0 && var.budget_usd <= 100
    error_message = "budget_usd must be between 1 and 100 USD."
  }
}

variable "force_destroy" {
  description = "Let `terraform destroy` delete the bucket with its objects. Keep false; set true only for the end-of-Week-2 teardown (see README)."
  type        = bool
  default     = false
}

variable "log_retention_days" {
  description = "Retention of the SageMaker training job logs (days). At least 365 (audit trail); the logs are a few KB per job."
  type        = number
  default     = 365
  validation {
    condition     = var.log_retention_days >= 365
    error_message = "log_retention_days must be at least 365."
  }
}
