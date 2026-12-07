# Scaling inputs. Every default keeps the module's earlier behaviour: unpublished $LATEST only,
# no alias, no provisioned concurrency, AWS-default asynchronous retries.

variable "provisioned_concurrent_executions" {
  description = "Pre-initialised execution environments on the \"live\" alias (removes cold starts; billed while configured). Setting it publishes versions and creates the alias; null (default) = none. Counts against the account concurrency limit."
  type        = number
  default     = null
  validation {
    condition     = var.provisioned_concurrent_executions == null || try(var.provisioned_concurrent_executions >= 1, false)
    error_message = "provisioned_concurrent_executions must be at least 1."
  }
}

variable "publish" {
  description = "Publish a new version on every code change and point the alias at it (forced on by provisioned_concurrent_executions)."
  type        = bool
  default     = false
}

variable "alias_name" {
  description = "Name of the alias created when versions are published."
  type        = string
  default     = "live"
}

variable "maximum_retry_attempts" {
  description = "Retries of failed asynchronous invocations, 0-2 (null = AWS default, 2). Failed events then go to dead_letter_target_arn."
  type        = number
  default     = null
}

variable "maximum_event_age_in_seconds" {
  description = "Maximum age of an asynchronous event before it is discarded or sent to the DLQ, 60-21600 (null = AWS default, 6 hours)."
  type        = number
  default     = null
}
