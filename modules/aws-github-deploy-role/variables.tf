variable "name" {
  description = "Name prefix, for example bos-dev."
  type        = string
}

variable "github_subject" {
  description = "Exact OIDC subject to trust, for example repo:my-org/bos-v1.5:ref:refs/heads/dev or repo:my-org/bos-v1.5:environment:staging. Wildcards are refused."
  type        = string

  validation {
    condition     = startswith(var.github_subject, "repo:") && !strcontains(var.github_subject, "*")
    error_message = "github_subject must be an exact repo:... subject with no wildcard."
  }
}

variable "instance_arn" {
  description = "The only host this role may run commands on."
  type        = string
}

variable "allow_start" {
  description = "Allow starting the host (dev is stopped at night)."
  type        = bool
  default     = false
}

variable "create_oidc_provider" {
  description = "Create GitHub's OIDC provider in this account. False when it exists already."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Tags for every resource."
  type        = map(string)
  default     = {}
}
