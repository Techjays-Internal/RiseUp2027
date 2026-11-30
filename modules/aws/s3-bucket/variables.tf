variable "name" {
  description = "Globally unique bucket name."
  type        = string
  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.name))
    error_message = "Bucket names are 3-63 characters: lowercase letters, digits, dots and hyphens."
  }
}

variable "kms_key_arn" {
  description = "KMS key for server-side encryption (SSE-KMS). Null falls back to SSE-S3 (AES256)."
  type        = string
  default     = null
}

variable "versioning" {
  description = "Keep previous object versions."
  type        = bool
  default     = true
}

variable "access_log_bucket" {
  description = "Bucket that receives server access logs; null disables access logging."
  type        = string
  default     = null
}

variable "lifecycle_rules" {
  description = "Lifecycle rules: prefix, optional transition (days + storage class), optional expiration, noncurrent version expiration."
  type = list(object({
    id                         = string
    prefix                     = optional(string, "")
    transition_days            = optional(number)
    transition_storage_class   = optional(string, "STANDARD_IA")
    expiration_days            = optional(number)
    noncurrent_expiration_days = optional(number, 90)
  }))
  default = []
}

variable "cloudfront_distribution_arns" {
  description = "CloudFront distributions allowed to read objects through Origin Access Control."
  type        = list(string)
  default     = []
}

variable "force_destroy" {
  description = "Delete all objects when the bucket is destroyed (development only)."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
