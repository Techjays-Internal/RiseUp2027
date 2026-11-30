variable "aws_account_id" {
  description = "Your sandbox account (12 digits). Set TF_VAR_aws_account_id in .env; never the BOS account."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "The aws_account_id must be 12 digits."
  }
}

variable "region" {
  description = "AWS region. BOS hosts must be in us-east-1 today: deploy/aws/env-from-ssm.py hard-codes REGION = \"us-east-1\"."
  type        = string
}

variable "owner" {
  description = "Owner tag: a team or person accountable for this environment's cost."
  type        = string
}

variable "availability_zone" {
  description = "AZ of the host's subnet."
  type        = string
}

variable "alarm_emails" {
  description = "Who gets alarm and budget emails. Set TF_VAR_alarm_emails in .env so addresses stay out of git. Required here: production-shaped means someone hears the alarms."
  type        = list(string)

  # Reviewer correction (3 Dec): the agent copied dev's `default = []`, so staging could come up with alarms and a
  # budget that notify nobody. Production-shaped means someone hears the alarms.
  validation {
    condition     = length(var.alarm_emails) >= 1
    error_message = "Staging needs at least one alarm email (TF_VAR_alarm_emails='[\"you@example.com\"]')."
  }
}

variable "ingress_cidrs" {
  description = "Who may reach 80 and 443 on the host."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "ami_id" {
  description = "Pin an AMI. Null: current Ubuntu 24.04 arm64 at create time."
  type        = string
  default     = null
}

variable "permissions_boundary_arn" {
  description = "Boundary for every role this environment creates (bootstrap output). Required when the pipeline applies; optional for a local apply."
  type        = string
  default     = null
}

variable "github_repository" {
  description = "owner/repo allowed to deploy BOS onto this host through OIDC. Null: no deploy role."
  type        = string
  default     = null
}

variable "github_oidc_provider_arn" {
  description = "The account's GitHub OIDC provider (bootstrap output). Needed with github_repository."
  type        = string
  default     = null
}

variable "monthly_budget_usd" {
  description = "AWS Budget for this environment (filtered by its Environment tag); alerts at 80% actual and 100% forecast."
  type        = number
  default     = 60

  validation {
    condition     = var.monthly_budget_usd > 0 && var.monthly_budget_usd <= 200
    error_message = "Keep the sandbox budget between 1 and 200 USD; raising it further is a decision for DECISIONS.md."
  }
}
