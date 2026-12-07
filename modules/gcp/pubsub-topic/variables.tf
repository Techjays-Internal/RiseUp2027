variable "name" {
  description = "Topic name. Subscription is <name>-sub, dead-letter topic <name>-dlq."
  type        = string
}

variable "kms_key_name" {
  description = "Optional CMEK crypto key (module kms-key output key_name)."
  type        = string
  default     = null
}

variable "message_retention_duration" {
  description = "How long messages are retained (seconds with an s suffix). Default 7 days."
  type        = string
  default     = "604800s"
}

variable "ack_deadline_seconds" {
  description = "Subscription acknowledgement deadline."
  type        = number
  default     = 30
}

variable "max_delivery_attempts" {
  description = "Deliveries before a message moves to the dead-letter topic (5-100)."
  type        = number
  default     = 5
}

variable "project" {
  description = "Project ID. Defaults to the provider project."
  type        = string
  default     = null
}

variable "labels" {
  description = "Labels applied to every resource that supports them."
  type        = map(string)
  default     = {}
}
