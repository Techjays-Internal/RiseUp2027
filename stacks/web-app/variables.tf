variable "project_id" {
  description = "GCP project the environment is deployed into."
  type        = string
}

variable "region" {
  description = "Region for every regional resource."
  type        = string
}

variable "app" {
  description = "Short application name, lowercase, for example bos or irona."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,11}$", var.app))
    error_message = "app must be 2-12 characters: lowercase letters, digits and hyphens."
  }
}

variable "env" {
  description = "Environment name: dev, stage or prod."
  type        = string

  validation {
    condition     = contains(["dev", "stage", "prod"], var.env)
    error_message = "env must be dev, stage or prod."
  }
}

variable "throwaway" {
  description = "True only for disposable demo environments: turns off deletion protection and lets buckets be deleted with data."
  type        = bool
  default     = false
}

variable "subnet_cidr" {
  description = "CIDR for the environment's subnet."
  type        = string
  default     = "10.20.0.0/24"
}

variable "enable_nat" {
  description = "Cloud NAT for outbound internet from the VPC (billed hourly). Cloud Run egress to the internet works without it."
  type        = bool
  default     = false
}

variable "service" {
  description = "Cloud Run settings for the app container."
  type = object({
    image             = optional(string, "us-docker.pkg.dev/cloudrun/container/hello")
    port              = optional(number, 8080)
    cpu               = optional(string, "1")
    memory            = optional(string, "512Mi")
    min_instances     = optional(number, 0)
    max_instances     = optional(number, 3)
    health_check_path = optional(string)
    public            = optional(bool, false)
  })
  default = {}
}

variable "postgres" {
  description = "Managed Postgres for the app."
  type = object({
    enabled           = optional(bool, false)
    tier              = optional(string, "db-g1-small")
    high_availability = optional(bool, false)
    database_name     = optional(string, "app")
    user_name         = optional(string, "app")
  })
  default = {}
}

variable "bucket" {
  description = "Private object storage for the app."
  type = object({
    enabled = optional(bool, false)
  })
  default = {}
}

variable "env_vars" {
  description = "Plain environment variables for the container. Never secrets."
  type        = map(string)
  default     = {}
}

variable "secret_env" {
  description = "Environment variable name to an existing Secret Manager secret ID, filled in by hand."
  type        = map(string)
  default     = {}
}

variable "labels" {
  description = "Extra labels for every resource."
  type        = map(string)
  default     = {}
}
