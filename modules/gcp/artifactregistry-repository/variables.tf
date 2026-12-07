variable "name" {
  description = "Repository ID."
  type        = string
}

variable "region" {
  description = "Repository location (region). Null (default) uses the provider region."
  type        = string
  default     = null
}

variable "keep_versions" {
  description = "Most recent versions kept by the cleanup policy."
  type        = number
  default     = 20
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
