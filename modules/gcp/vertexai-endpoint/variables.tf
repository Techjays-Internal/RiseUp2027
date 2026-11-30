variable "name" {
  description = "Endpoint display name."
  type        = string
}

variable "region" {
  description = "Region."
  type        = string
  default     = "us-central1"
}

variable "network" {
  description = "Full VPC network name (projects/<number>/global/networks/<name>) for private endpoints; null for a public endpoint."
  type        = string
  default     = null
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
