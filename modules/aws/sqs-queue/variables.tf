variable "name" {
  description = "Queue name (\".fifo\" is appended for FIFO queues). The dead-letter queue is \"<name>-dlq\"."
  type        = string
}

variable "kms_key_arn" {
  description = "KMS key for queue encryption; null uses SQS-managed encryption."
  type        = string
  default     = null
}

variable "fifo" {
  description = "Create FIFO queues (ordered, exactly-once)."
  type        = bool
  default     = false
}

variable "content_based_deduplication" {
  description = "FIFO only: deduplicate on message body hash."
  type        = bool
  default     = true
}

variable "visibility_timeout_seconds" {
  description = "How long a received message stays hidden; set above the consumer's processing time."
  type        = number
  default     = 60
}

variable "message_retention_seconds" {
  description = "How long unprocessed messages are kept (60-1209600)."
  type        = number
  default     = 345600 # 4 days
}

variable "max_receive_count" {
  description = "Receives before a message moves to the dead-letter queue."
  type        = number
  default     = 5
  validation {
    condition     = var.max_receive_count >= 1 && var.max_receive_count <= 1000
    error_message = "max_receive_count must be 1-1000."
  }
}

variable "allowed_sns_topic_arns" {
  description = "SNS topics allowed to send messages to the queue."
  type        = list(string)
  default     = []
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
