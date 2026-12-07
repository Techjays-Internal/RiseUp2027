variable "name" {
  description = "Globally unique bucket name."
  type        = string
}

variable "location" {
  description = "Bucket location (region or multi-region). Must match the CMEK key location."
  type        = string
  default     = "US-CENTRAL1"
}

variable "storage_class" {
  description = "STANDARD, NEARLINE, COLDLINE or ARCHIVE."
  type        = string
  default     = "STANDARD"
}

variable "kms_key_name" {
  description = "Optional CMEK crypto key (module kms-key output key_name)."
  type        = string
  default     = null
}

variable "log_bucket" {
  description = "Bucket that receives usage and storage logs. Recommended for production."
  type        = string
  default     = null
}

variable "noncurrent_versions_to_keep" {
  description = "Delete archived object versions beyond this many newer versions."
  type        = number
  default     = 5
}

variable "force_destroy" {
  description = "Allow destroying a bucket that still contains objects (development only)."
  type        = bool
  default     = false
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
