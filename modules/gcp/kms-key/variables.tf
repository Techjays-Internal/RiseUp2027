variable "name" {
  description = "Key ring name (usually the application name). The crypto key is named <name>-key."
  type        = string
}

variable "location" {
  description = "Key ring location. Use the region of the resources it encrypts (CMEK keys must be co-located). Null (default) uses the provider region."
  type        = string
  default     = null
}

variable "rotation_period" {
  description = "Automatic rotation period (seconds with an s suffix). Default 90 days."
  type        = string
  default     = "7776000s"
}

variable "protection_level" {
  description = "SOFTWARE or HSM."
  type        = string
  default     = "SOFTWARE"
  validation {
    condition     = contains(["SOFTWARE", "HSM"], var.protection_level)
    error_message = "protection_level must be SOFTWARE or HSM."
  }
}

variable "encrypter_members" {
  description = "IAM members (e.g. service agents) granted encrypt/decrypt on the key."
  type        = list(string)
  default     = []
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
