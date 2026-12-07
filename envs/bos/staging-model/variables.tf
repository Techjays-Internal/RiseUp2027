variable "aws_account_id" {
  description = "Sandbox account ID (TF_VAR_aws_account_id from config.aws.env). The provider refuses any other account."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id)) && !contains(["851725643801"], var.aws_account_id)
    error_message = "Use your sandbox account: never BOS's production account. The provider refuses any other account too."
  }
}

variable "region" {
  description = "AWS region (us-east-1, like BOS staging)."
  type        = string
  default     = "us-east-1"
}

variable "alert_emails" {
  description = "Who gets alarm and budget emails (TF_VAR_alert_emails). Kept out of git."
  type        = list(string)
  default     = []
}

variable "artifact_bucket" {
  description = "Release-bundle bucket from bootstrap-aws (TF_VAR_artifact_bucket): the host pulls the model files and the serving bundle from <bucket>/bos-staging-model/."
  type        = string
  default     = ""
}

variable "instance_type" {
  description = "Serving host. c7g.2xlarge: 8 Graviton3 vCPUs, 16 GB, about 0.29 USD an hour on demand (DECISIONS.md D25). CPU only: the sandbox has no GPU quota."
  type        = string
  default     = "c7g.2xlarge"
}

variable "p95_latency_ms" {
  description = "Latency alarm: p95 across models above this for 3 of 5 minutes. Set from the measured p95 at the planned load plus headroom (llmops/results)."
  type        = number
  default     = 5000
}
