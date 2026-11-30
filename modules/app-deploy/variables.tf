variable "name" {
  description = "Name prefix, for example \"bos-dev\". The document is \"<name>-app\"."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,30}$", var.name))
    error_message = "The name must be 3-31 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "ssm_prefix" {
  description = "This environment's parameter prefix (secrets module), for example \"/bos-dev\"."
  type        = string

  validation {
    condition     = can(regex("^/bos-[a-z0-9-]+$", var.ssm_prefix))
    error_message = "The prefix must look like /bos-<env>."
  }
}

variable "other_env_prefixes" {
  description = "Other environments' prefixes the host must NOT be able to read; preflight proves the IAM scoping against each. Empty: skip that check."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for p in var.other_env_prefixes : can(regex("^/bos-[a-z0-9-]+$", p))])
    error_message = "Each other prefix must look like /bos-<env>."
  }
  validation {
    condition     = !contains(var.other_env_prefixes, var.ssm_prefix)
    error_message = "other_env_prefixes must not contain this environment's own prefix."
  }
}

variable "region" {
  description = "Region of the parameters (us-east-1: env-from-ssm.py hard-codes it)."
  type        = string
}

variable "min_parameters" {
  description = "Parameters the host must see under its prefix. env-from-ssm.py's REQUIRED list has 14."
  type        = number
  default     = 14
}

variable "expect_data_volume" {
  description = "Preflight fails unless /var/lib/docker is a separate mount (modules/storage)."
  type        = bool
  default     = true
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}

variable "artifacts_bucket" {
  description = "Bucket of release bundles (modules/artifacts). Null: the deploy action stops, changing nothing."
  type        = string
  default     = null
}

variable "build_parallelism" {
  description = "How many images Compose builds at once (COMPOSE_PARALLEL_LIMIT). 1 keeps a 2 GB host from running out of memory."
  type        = number
  default     = 1

  validation {
    condition     = var.build_parallelism >= 1 && var.build_parallelism <= 8
    error_message = "Build 1 to 8 images at once."
  }
}

variable "timeout_seconds" {
  description = "How long a deploy may run on the host: the first build of four images on a small host is slow."
  type        = number
  default     = 7200

  validation {
    condition     = var.timeout_seconds >= 600 && var.timeout_seconds <= 14400
    error_message = "Between 10 minutes and 4 hours."
  }
}

variable "registry" {
  description = "modules/registry registry. Set: the deploy pulls the release's images (built by modules/image-build) and starts them without building. Null: the host builds the images itself (D58)."
  type        = string
  default     = null
}

variable "repository_prefix" {
  description = "modules/registry repository_prefix (images are <registry>/<prefix>/<image>:<release>). Needed with registry."
  type        = string
  default     = null
}

variable "images" {
  description = "modules/registry images: each is pulled and tagged bos-v15-<image>:v1.5, the name BOS's compose file runs."
  type        = list(string)
  default     = ["memory", "brain", "salesops", "mission-control"]
}
