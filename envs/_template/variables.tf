variable "project_id" {
  description = "GCP project the environment is deployed into."
  type        = string
}

variable "region" {
  description = "Region for every regional resource."
  type        = string
}

variable "app" {
  description = "Application name; selects apps/<app>/profile.yaml."
  type        = string
}

variable "env" {
  description = "Environment name: dev, stage or prod."
  type        = string
}
