variable "name" {
  description = "Network name (usually the application name)."
  type        = string
}

variable "region" {
  description = "Region of the private subnet. Null (default) uses the provider region."
  type        = string
  default     = null
}

variable "cidr" {
  description = "Primary range of the private subnet."
  type        = string
  default     = "10.60.0.0/20"
}

variable "private_service_access" {
  description = "Reserve a range and peer with Service Networking (Cloud SQL private IP). Not supported by the local emulator."
  type        = bool
  default     = true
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
