variable "name" {
  description = "Topic name (\".fifo\" is appended for FIFO topics)."
  type        = string
}

variable "kms_key_arn" {
  description = "KMS key for topic encryption; null uses the AWS-managed SNS key."
  type        = string
  default     = null
}

variable "fifo" {
  description = "Create a FIFO topic."
  type        = bool
  default     = false
}

variable "sqs_subscriptions" {
  description = "SQS queues to subscribe: label => queue ARN. The queue must allow this topic (sqs-queue allowed_sns_topic_arns)."
  type        = map(string)
  default     = {}
}

variable "lambda_subscriptions" {
  description = "Lambda functions to subscribe: label => function ARN. The function needs a permission for sns.amazonaws.com."
  type        = map(string)
  default     = {}
}

variable "http_retries" {
  description = "Delivery retries for HTTP/S endpoints."
  type        = number
  default     = 3
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
