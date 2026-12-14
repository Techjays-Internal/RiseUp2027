variable "name" {
  description = "Name prefix, for example bos-dev."
  type        = string
}

variable "instance_id" {
  description = "Host to start and stop."
  type        = string
}

variable "instance_arn" {
  description = "ARN of the same host; the scheduler role may act on it alone."
  type        = string
}

variable "timezone" {
  description = "Time zone for the cron expressions."
  type        = string
  default     = "Asia/Kolkata"
}

variable "start_cron" {
  description = "When to start (EventBridge cron, 6 fields). Default 09:00 weekdays, like BOS dev today."
  type        = string
  default     = "0 9 ? * MON-FRI *"
}

variable "stop_cron" {
  description = "When to stop. Default 21:00 weekdays."
  type        = string
  default     = "0 21 ? * MON-FRI *"
}

variable "tags" {
  description = "Tags for the role."
  type        = map(string)
  default     = {}
}
