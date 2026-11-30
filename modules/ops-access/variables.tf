variable "name" {
  description = "Name prefix, for example \"bos-dev\". The role is \"<name>-github-ops\"."
  type        = string
}

variable "github_repository" {
  description = "owner/repo whose workflows may run commands on the host."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "The github_repository must be owner/repo."
  }
}

variable "github_environment" {
  description = "GitHub environment the workflow job must run in (its protection rules are the approval gate)."
  type        = string
}

variable "oidc_provider_arn" {
  description = "ARN of the account's GitHub OIDC provider (the github-oidc module creates it)."
  type        = string
}

variable "instance_arn" {
  description = "The host this role may run commands on and start."
  type        = string
}

variable "permissions_boundary_arn" {
  description = "Permissions boundary for the role. Null: none."
  type        = string
  default     = null
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
