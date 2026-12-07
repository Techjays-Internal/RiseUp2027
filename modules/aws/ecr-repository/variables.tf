variable "name" {
  description = "Repository name, e.g. <app>/<service>."
  type        = string
}

variable "kms_key_arn" {
  description = "Customer-managed KMS key for image encryption (module kms-key output key_arn). Null uses the AWS-managed ECR key."
  type        = string
  default     = null
}

variable "max_image_count" {
  description = "Number of most recent images to keep; older images expire."
  type        = number
  default     = 30
}

variable "force_delete" {
  description = "Allow deleting the repository while it still holds images (test environments only)."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
