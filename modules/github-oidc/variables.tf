variable "account_id" {
  description = "The sandbox account. Passed in, never hard-coded."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "The account_id must be 12 digits."
  }
}

variable "github_repository" {
  description = "owner/repo whose workflows run the pipeline."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "The github_repository must be owner/repo."
  }
}

variable "environments" {
  description = "BOS environments the pipeline manages. Each gets its own apply role, trusted only from GitHub environment \"bos-<env>\"."
  type        = list(string)
  default     = ["dev", "staging"]
}

variable "plan_branch" {
  description = "Branch whose workflow runs may assume the read-only plan role."
  type        = string
  default     = "main"
}

variable "state_bucket_name" {
  description = "S3 bucket that holds the Terraform state (the state-backend module's output)."
  type        = string
}

variable "create_oidc_provider" {
  description = "Create the account's GitHub OIDC provider. False if the account already has one (an account can hold only one per URL)."
  type        = bool
  default     = true
}

variable "existing_oidc_provider_arn" {
  description = "ARN of an existing GitHub OIDC provider, when create_oidc_provider is false."
  type        = string
  default     = null
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
