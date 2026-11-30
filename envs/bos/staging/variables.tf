variable "aws_account_id" {
  description = "Sandbox account ID (TF_VAR_aws_account_id from config.aws.env). The provider refuses any other account."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id)) && !contains(["851725643801"], var.aws_account_id)
    error_message = "Use your sandbox account: never BOS's production account. The provider refuses any other account too."
  }
}

variable "region" {
  description = "AWS region (us-east-1, where BOS runs today)."
  type        = string
  default     = "us-east-1"
}

variable "alert_emails" {
  description = "Who gets alarm and budget emails (TF_VAR_alert_emails). Kept out of git."
  type        = list(string)
  default     = []
}

variable "github_subject" {
  description = "Exact GitHub OIDC subject allowed to deploy to staging, for example repo:org/bos-v1.5:ref:refs/heads/staging. Empty: no deploy role."
  type        = string
  default     = ""
}

variable "artifact_bucket" {
  description = "Release-bundle bucket from bootstrap-aws (TF_VAR_artifact_bucket from config.aws.env). Empty: the host gets no access."
  type        = string
  default     = ""
}

variable "ingress_cidrs" {
  description = "Who may reach the site on 80 and 443."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "termination_protection" {
  description = "Block terminating the staging host. Stays true; `make bos-staging-down` sets it to false for one approved change just before the destroy."
  type        = bool
  default     = true
}
