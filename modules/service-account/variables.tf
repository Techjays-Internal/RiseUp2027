variable "project_id" {
  description = "GCP project for the service account."
  type        = string
}

variable "account_id" {
  description = "Account ID, 6 to 30 characters, lowercase with hyphens."
  type        = string
}

variable "display_name" {
  description = "Human-readable name shown in the console."
  type        = string
}

variable "project_roles" {
  description = "Project-level roles to grant. Keep this short: prefer resource-level grants."
  type        = list(string)
  default     = []
}
