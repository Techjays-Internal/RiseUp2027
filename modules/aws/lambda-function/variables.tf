variable "name" {
  description = "Function name."
  type        = string
}

variable "filename" {
  description = "Path to the zip package (Zip functions). Set exactly one of filename or image_uri."
  type        = string
  default     = null
}

variable "source_code_hash" {
  description = "Base64 SHA-256 of the zip package, so code changes trigger an update."
  type        = string
  default     = null
}

variable "image_uri" {
  description = "Container image URI (Image functions). Set exactly one of filename or image_uri."
  type        = string
  default     = null
}

variable "runtime" {
  description = "Runtime for Zip functions, e.g. python3.13 or nodejs22.x."
  type        = string
  default     = "python3.13"
}

variable "handler" {
  description = "Handler for Zip functions, e.g. app.handler."
  type        = string
  default     = "app.handler"
}

variable "memory_size" {
  description = "Memory in MB."
  type        = number
  default     = 256
}

variable "timeout" {
  description = "Timeout in seconds."
  type        = number
  default     = 30
}

variable "reserved_concurrent_executions" {
  description = "Concurrency reserved for (and capping) this function. -1 (default) means unreserved: new AWS accounts have a total limit of 10 and must keep 10 unreserved, so any reservation fails there. Set it where the account limit allows."
  type        = number
  default     = -1
}

variable "environment" {
  description = "Plain, NON-SECRET environment variables (encrypted at rest with kms_key_arn). Read secrets from Secrets Manager at runtime instead."
  type        = map(string)
  default     = {}
}

variable "dead_letter_target_arn" {
  description = "SQS queue (or SNS topic) ARN for failed asynchronous invocations."
  type        = string
  default     = null
}

variable "subnet_ids" {
  description = "Private subnets to run the function in a VPC (needed to reach private resources). Empty = no VPC."
  type        = list(string)
  default     = []
}

variable "security_group_ids" {
  description = "Security groups when running in a VPC."
  type        = list(string)
  default     = []
}

variable "additional_policy_statements" {
  description = "Extra least-privilege IAM statements the function needs (e.g. read one DynamoDB table)."
  type        = list(any)
  default     = []
}

variable "log_retention_days" {
  description = "Log retention in days."
  type        = number
  default     = 365
}

variable "kms_key_arn" {
  description = "Customer-managed KMS key for environment variables and logs (module kms-key output key_arn)."
  type        = string
  default     = null
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}

variable "code_signing_config_arn" {
  description = "Lambda code signing configuration (AWS Signer) that only allows trusted, signed packages. Recommended in production."
  type        = string
  default     = null
}
