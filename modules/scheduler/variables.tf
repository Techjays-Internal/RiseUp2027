variable "name" {
  description = "Name prefix, for example \"bos-dev\"."
  type        = string
}

variable "instance_id" {
  description = "Instance to start and stop."
  type        = string
}

variable "instance_arn" {
  description = "ARN of that instance: the scheduler role may start and stop it and nothing else."
  type        = string
}

variable "timezone" {
  description = "IANA timezone of the cron expressions."
  type        = string
  default     = "Asia/Kolkata"
}

variable "start_cron" {
  description = "When to start the host. Today's dev server: 09:00 IST on weekdays."
  type        = string
  default     = "cron(0 9 ? * MON-FRI *)"
}

variable "stop_cron" {
  description = "When to stop the host. Today's dev server: 21:00 IST on weekdays."
  type        = string
  default     = "cron(0 21 ? * MON-FRI *)"
}

variable "kms_key_arn" {
  description = "Customer-managed key that encrypts the schedules' target input. Null: an AWS-owned key."
  type        = string
  default     = null
}

variable "permissions_boundary_arn" {
  description = "Permissions boundary for the scheduler role. Null: none."
  type        = string
  default     = null
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
