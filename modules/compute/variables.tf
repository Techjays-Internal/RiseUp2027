variable "name" {
  description = "Name prefix, for example \"bos-dev\". The instance is \"<name>-host\"."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,30}$", var.name))
    error_message = "The name must be 3-31 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "bos_env" {
  description = "BOS_ENV written to the host's server.env: \"dev\" (deploys every repo's dev branch) or \"prod\" (the production branches; staging uses this). The deploy script accepts only these two."
  type        = string

  validation {
    condition     = contains(["dev", "prod"], var.bos_env)
    error_message = "The bos_env must be dev or prod: salesops-v15-deploy.sh and env-from-ssm.py refuse anything else."
  }
}

variable "ssm_prefix" {
  description = "BOS_SSM_PREFIX written to server.env: where env-from-ssm.py reads this host's settings."
  type        = string
}

variable "vpc_id" {
  description = "VPC of the host."
  type        = string
}

variable "subnet_id" {
  description = "Public subnet of the host."
  type        = string
}

variable "security_group_ids" {
  description = "Security groups of the host (modules/security)."
  type        = list(string)

  validation {
    condition     = length(var.security_group_ids) >= 1
    error_message = "Give the host at least one security group."
  }
}

variable "attach_data_volume" {
  description = "Attach data_volume_id and mount it at /var/lib/docker. False: Docker data stays on the root disk, as in Week 1."
  type        = bool
  default     = false
}

variable "data_volume_id" {
  description = "EBS volume for /var/lib/docker (modules/storage), in the subnet's AZ. Used when attach_data_volume is true."
  type        = string
  default     = null
}

variable "instance_type" {
  description = "EC2 type. Graviton (t4g) matches the Brain image, which is built for linux/arm64."
  type        = string
  default     = "t4g.medium"
}

variable "architecture" {
  description = "CPU architecture of the AMI looked up when ami_id is null."
  type        = string
  default     = "arm64"

  validation {
    condition     = contains(["arm64", "amd64"], var.architecture)
    error_message = "The architecture must be arm64 or amd64."
  }
}

variable "ami_id" {
  description = "AMI to use. Null: the current Ubuntu 24.04 LTS for the architecture, from Canonical's public SSM parameter."
  type        = string
  default     = null
}

variable "root_volume_size_gb" {
  description = "Root disk in GB: the OS, plus the Docker data when no data volume is given."
  type        = number
  default     = 20

  validation {
    condition     = var.root_volume_size_gb >= 20
    error_message = "Give the root disk at least 20 GB."
  }
}

variable "swap_size_gb" {
  description = "Swap file in GB. Today's dev server runs a 2 GB t4g.small with 4 GB swap; 0 turns it off."
  type        = number
  default     = 0
}

variable "kms_key_arn" {
  description = "KMS key for the root volume. Null: the account's default EBS key (aws/ebs). Encryption is always on."
  type        = string
  default     = null
}

variable "parameter_read_policy_json" {
  description = "IAM policy (JSON) that lets the host read its own SSM prefix: the secrets module's read_policy_json."
  type        = string
}

variable "additional_policies" {
  description = "Extra inline policies for the host role, name -> JSON (for example artifacts = module.artifacts.read_policy_json)."
  type        = map(string)
  default     = {}
}

variable "permissions_boundary_arn" {
  description = "Permissions boundary for the host role. Null: none."
  type        = string
  default     = null
}

variable "termination_protection" {
  description = "Protect the instance from accidental termination. Safe default true; sandboxes that must tear down in one step set false."
  type        = bool
  default     = true
}

variable "detailed_monitoring" {
  description = "One-minute CloudWatch metrics (small extra cost)."
  type        = bool
  default     = true
}

variable "snapshot_tag_value" {
  description = "Value of the instance's and root volume's Snapshot tag; the backup module's DLM policy targets it."
  type        = string
}

variable "uv_version" {
  description = "uv release installed for the bos user (the deploy script runs `uv run`). Pinned, never \"latest\"."
  type        = string
  default     = "0.5.11"
}

variable "sandbox_compose_overlay" {
  description = "Contents of a Compose overlay written to /opt/salesops-v15/local/docker-compose.sandbox.yml (keeps the Gmail reader and worker off). Empty: none."
  type        = string
  default     = ""
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
