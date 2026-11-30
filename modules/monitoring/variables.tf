variable "name" {
  description = "Name prefix, for example \"bos-dev\"."
  type        = string
}

variable "environment" {
  description = "Environment name, used for the budget's tag filter (Environment=<this>)."
  type        = string
}

variable "instance_id" {
  description = "The host instance to watch."
  type        = string
}

variable "kms_key_arn" {
  description = "KMS key for the alarm topic. Must let cloudwatch.amazonaws.com use it (the kms module does)."
  type        = string
}

variable "alarm_emails" {
  description = "Who gets alarm and budget emails. Each address must confirm its SNS subscription once."
  type        = list(string)
  default     = []
}

variable "auto_recover" {
  description = "Recover the instance onto new hardware when the system status check fails."
  type        = bool
  default     = true
}

variable "cpu_credit_alarm" {
  description = "Alarm when a burstable (t-family) instance runs low on CPU credits."
  type        = bool
  default     = true
}

variable "monthly_budget_usd" {
  description = "Monthly budget in USD. Today's dev server: $25. 0 turns the budget off."
  type        = number
  default     = 25
}

variable "budget_filter_by_tag" {
  description = "Count only costs tagged Environment=<environment>. Needs the Environment cost allocation tag activated in Billing, or the budget sees $0."
  type        = bool
  default     = true
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
