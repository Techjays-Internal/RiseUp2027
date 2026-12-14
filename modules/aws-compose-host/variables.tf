variable "name" {
  description = "Host name and resource prefix, for example bos-dev."
  type        = string

  # Cloud Posse's null-label caps ids for the same reason: the longest name built from this
  # is "<name>-host" on the IAM role and instance profile, and AWS limits those to 64.
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,30}$", var.name))
    error_message = "name must be 2-31 characters: lowercase letters, digits, hyphens, starting with a letter."
  }
}

variable "bos_env" {
  description = "BOS_ENV written to local/server.env: dev or prod (BOS's deploy scripts know these two; staging runs as prod-shaped)."
  type        = string

  validation {
    condition     = contains(["dev", "prod"], var.bos_env)
    error_message = "bos_env must be dev or prod, the values BOS's deploy scripts understand."
  }
}

variable "ssm_prefix" {
  description = "Parameter Store prefix this host may read, for example /bos-dev. Must not be a production prefix."
  type        = string

  validation {
    condition     = can(regex("^/[a-z0-9-]+$", var.ssm_prefix)) && !contains(["/salesops-v15", "/salesops-dev"], var.ssm_prefix)
    error_message = "ssm_prefix must look like /bos-dev and must not be BOS's real prefixes."
  }
}

variable "vpc_id" {
  description = "VPC for the security group."
  type        = string
}

variable "subnet_id" {
  description = "Public subnet for the host."
  type        = string
}

variable "instance_type" {
  description = "Graviton (arm64) instance type. BOS needs at least 4 GB in production; dev runs t4g.small with swap."
  type        = string
  default     = "t4g.small"

  validation {
    condition     = can(regex("^[a-z][0-9]+g[a-z]*\\.", var.instance_type))
    error_message = "Use a Graviton (arm64) type such as t4g.small or t4g.medium: the Brain's image is linux/arm64."
  }
}

variable "root_volume_gb" {
  description = "Root disk size. BOS keeps Postgres, images and build cache here."
  type        = number
  default     = 30
}

variable "swap_gb" {
  description = "Swap file size in GB; 0 for none."
  type        = number
  default     = 4
}

variable "kms_key_arn" {
  description = "KMS key for the root disk. Null uses the account's default EBS key (still encrypted)."
  type        = string
  default     = null
}

variable "ingress_cidrs" {
  description = "Who may reach ports 80 and 443. The site is public, like BOS today; narrow it for a private demo."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "termination_protection" {
  description = "Block terminating the host from the API. On for prod-like environments."
  type        = bool
  default     = false
}

variable "detailed_monitoring" {
  description = "One-minute EC2 metrics (billed). Off for dev."
  type        = bool
  default     = false
}

variable "compose_version" {
  description = "Docker Compose v2 plugin version installed at first boot."
  type        = string
  default     = "2.32.4"
}

variable "artifact_bucket_arn" {
  description = "Bucket holding release bundles. The host may read only objects under <name>/ in it. Null: no access."
  type        = string
  default     = null
}

variable "evidence_upload" {
  description = "Let the host upload incident evidence bundles (agentops/collect) to <artifact bucket>/<name>/evidence/, write-only. Needs artifact_bucket_arn."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Tags for every resource, merged over the provider's default_tags."
  type        = map(string)
  default     = {}
}
