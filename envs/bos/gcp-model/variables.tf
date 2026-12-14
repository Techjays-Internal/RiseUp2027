variable "project_id" {
  description = "GCP project. Only the bootcamp sandbox; scripts/gcp/tf.sh refuses any other."
  type        = string

  validation {
    condition     = var.project_id == "riseup-devops-sandbox"
    error_message = "Deploy only to riseup-devops-sandbox (the capped bootcamp project)."
  }
}

variable "region" {
  description = "Cloud Run, bucket and registry region."
  type        = string
  default     = "us-central1"
}

variable "gateway_image" {
  description = "Gateway image by digest (written by scripts/gcp/model-release.sh to images.auto.tfvars). Empty: no service yet."
  type        = string
  default     = ""
}

variable "llama_image" {
  description = "llama.cpp server image by digest, mirrored into the registry (written by the release script)."
  type        = string
  default     = ""
}

variable "gateway_key_hashes" {
  description = "client:sha256 of each demo key (the key itself stays in llmops/.cache/gcp-demo-key, git-ignored)."
  type        = string
  default     = ""
}

variable "invokers" {
  description = "Who may call the service (TF_VAR_invokers, from config): IAM members, never allUsers."
  type        = list(string)
  default     = []
}

variable "min_instances" {
  description = "1 during a demo (no cold start), 0 otherwise (nothing to pay while idle)."
  type        = number
  default     = 0
}
