variable "name" {
  description = "Environment resource prefix, for example \"bos-dev\"."
  type        = string

  validation {
    condition     = can(regex("^bos-[a-z0-9-]+$", var.name))
    error_message = "The name must look like bos-<env>."
  }
}

variable "account_id" {
  description = "The sandbox account: only CodeBuild calls on its behalf may assume the build role."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{12}$", var.account_id))
    error_message = "A 12-digit account ID."
  }
}

variable "region" {
  description = "Region, for the kms:ViaService conditions."
  type        = string
}

variable "kms_key_arn" {
  description = "The environment's KMS key (build logs, the project)."
  type        = string
}

variable "artifacts_bucket" {
  description = "The artifacts bucket holding releases/<release id>/ (modules/artifacts)."
  type        = string
}

variable "read_releases_policy_json" {
  description = "modules/artifacts read_policy_json: read releases/* only."
  type        = string
}

variable "registry" {
  description = "modules/registry registry: <account>.dkr.ecr.<region>.amazonaws.com."
  type        = string
}

variable "repository_prefix" {
  description = "modules/registry repository_prefix: images go to <prefix>/<image>."
  type        = string
}

variable "images" {
  description = "modules/registry images: the bos-v15-<image>:v1.5 images compose builds."
  type        = list(string)
}

variable "push_policy_json" {
  description = "modules/registry push_policy_json: push to this environment's repositories only."
  type        = string
}

variable "compute_type" {
  description = "CodeBuild arm64 size. BUILD_GENERAL1_SMALL (2 vCPU) is enough; BUILD_GENERAL1_LARGE builds faster at about 4x the per-minute price."
  type        = string
  default     = "BUILD_GENERAL1_SMALL"

  validation {
    condition     = contains(["BUILD_GENERAL1_SMALL", "BUILD_GENERAL1_LARGE"], var.compute_type)
    error_message = "BUILD_GENERAL1_SMALL or BUILD_GENERAL1_LARGE (the arm64 sizes)."
  }
}

variable "build_image" {
  description = "CodeBuild's managed Amazon Linux 2023 arm64 image."
  type        = string
  default     = "aws/codebuild/amazonlinux-aarch64-standard:3.0"
}

variable "compose_version" {
  description = "Docker Compose plugin installed only if the build image lacks one."
  type        = string
  default     = "v2.29.7"
}

variable "buildx_version" {
  description = "Docker buildx plugin installed only if the build image lacks one (compose needs it for additional_contexts)."
  type        = string
  default     = "v0.17.1"
}

variable "timeout_minutes" {
  description = "A build that runs longer is stopped."
  type        = number
  default     = 60
}

variable "log_retention_days" {
  description = "Build log retention."
  type        = number
  default     = 30
}

variable "permissions_boundary_arn" {
  description = "Permissions boundary for the build role (bootstrap), or null."
  type        = string
  default     = null
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
