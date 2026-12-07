variable "name" {
  description = "Function name."
  type        = string
}

variable "region" {
  description = "Region. Null (default) uses the provider region."
  type        = string
  default     = null
}

variable "runtime" {
  description = "Runtime, e.g. python313, nodejs22, go124."
  type        = string
}

variable "entry_point" {
  description = "Function entry point."
  type        = string
}

variable "source_bucket" {
  description = "Bucket holding the source archive (module gcs-bucket output name)."
  type        = string
}

variable "source_object" {
  description = "Source archive object (zip)."
  type        = string
}

variable "memory" {
  description = "Available memory, e.g. 256M."
  type        = string
  default     = "256M"
}

variable "timeout_seconds" {
  description = "Request timeout."
  type        = number
  default     = 60
}

variable "max_instances" {
  description = "Maximum instances."
  type        = number
  default     = 3
}

variable "ingress" {
  description = "ALLOW_INTERNAL_ONLY (default), ALLOW_INTERNAL_AND_GCLB or ALLOW_ALL."
  type        = string
  default     = "ALLOW_INTERNAL_ONLY"
}

variable "environment" {
  description = "Plain, NON-SECRET environment variables."
  type        = map(string)
  default     = {}
}

variable "secrets" {
  description = "Secret environment variables: env var name => Secret Manager secret ID."
  type        = map(string)
  default     = {}
}

variable "kms_key_name" {
  description = "Optional CMEK crypto key (module kms-key output key_name)."
  type        = string
  default     = null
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
