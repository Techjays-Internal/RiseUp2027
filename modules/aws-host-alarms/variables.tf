variable "name" {
  description = "Name prefix, for example bos-staging."
  type        = string
}

variable "instance_id" {
  description = "The host to watch."
  type        = string
}

variable "alert_emails" {
  description = "Addresses subscribed to the alert topic (each must confirm by email). Pass from tfvars, not code."
  type        = list(string)
  default     = []
}

variable "stopped_on_schedule" {
  description = "True when the host is stopped at night (dev): missing data then is not an alarm."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Tags for every resource."
  type        = map(string)
  default     = {}
}
