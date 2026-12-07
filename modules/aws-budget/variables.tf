variable "name" {
  description = "Name prefix, for example bos-dev."
  type        = string
}

variable "monthly_usd" {
  description = "Monthly limit in USD. BOS dev today: 25."
  type        = number
}

variable "tag_key" {
  description = "Cost allocation tag that identifies the environment."
  type        = string
  default     = "env"
}

variable "tag_value" {
  description = "Value of that tag for this environment."
  type        = string
}

variable "thresholds_percent" {
  description = "Alert at these percentages of the limit; above 100 alerts on the forecast."
  type        = list(number)
  default     = [50, 90, 100, 120]
}

variable "emails" {
  description = "Who gets budget alerts. Pass from tfvars, not code."
  type        = list(string)
  default     = []
}

variable "sns_topic_arns" {
  description = "SNS topics that also get budget alerts."
  type        = list(string)
  default     = []
}
