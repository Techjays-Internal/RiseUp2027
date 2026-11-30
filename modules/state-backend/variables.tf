variable "bucket_name" {
  description = "Globally unique bucket name for Terraform state, for example \"bos-tfstate-<account-id>\"."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{2,62}$", var.bucket_name))
    error_message = "The bucket_name must be a valid S3 bucket name."
  }
}

variable "noncurrent_version_days" {
  description = "How long old state versions are kept (they are the undo button for a bad apply)."
  type        = number
  default     = 90
}

variable "force_destroy" {
  description = "Allow deleting the bucket with state in it. Safe default false."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
