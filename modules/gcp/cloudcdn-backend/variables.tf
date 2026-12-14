variable "name" {
  description = "Name prefix for the load balancer resources."
  type        = string
}

variable "bucket_name" {
  description = "Origin bucket (module gcs-bucket output name)."
  type        = string
}

variable "domains" {
  description = "Domains for the Google-managed certificate."
  type        = list(string)
}

variable "default_ttl" {
  description = "Default cache TTL in seconds."
  type        = number
  default     = 3600
}

variable "max_ttl" {
  description = "Maximum cache TTL in seconds."
  type        = number
  default     = 86400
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
