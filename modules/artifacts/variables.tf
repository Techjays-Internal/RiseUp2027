variable "bucket_name" {
  description = "Globally unique bucket name, for example \"bos-dev-artifacts-<account id>\"."
  type        = string

  validation {
    condition     = can(regex("^bos-[a-z0-9-]+-artifacts-[0-9]{12}$", var.bucket_name))
    error_message = "The bucket name must look like bos-<env>-artifacts-<12-digit account id>."
  }
}

variable "kms_key_arn" {
  description = "The environment's KMS key: encrypts every bundle at rest."
  type        = string
}

variable "region" {
  description = "Region of the bucket, for the kms:ViaService condition."
  type        = string
}

variable "release_retention_days" {
  description = "Days a release bundle is kept. The source snapshots stay on the deployer's machine; this is only a delivery channel."
  type        = number
  default     = 30

  validation {
    condition     = var.release_retention_days >= 1 && var.release_retention_days <= 365
    error_message = "Keep releases between 1 and 365 days."
  }
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
