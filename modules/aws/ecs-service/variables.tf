variable "name" {
  description = "Service name. Also its DNS name: <name>.<namespace>."
  type        = string
}
variable "cluster_arn" {
  description = "ECS cluster ARN (module ecs-cluster output arn)."
  type        = string
}
variable "cluster_name" {
  description = "ECS cluster name (module ecs-cluster output name)."
  type        = string
}
variable "image" {
  description = "Container image reference."
  type        = string
}
variable "port" {
  description = "Container port the service listens on; null for workers."
  type        = number
  default     = null
}
variable "cpu" {
  description = "Fargate CPU units (256, 512, 1024, ...)."
  type        = number
  default     = 256
}
variable "memory" {
  description = "Fargate memory in MiB, valid for the chosen cpu."
  type        = number
  default     = 512
}
variable "desired_count" {
  description = "Number of tasks."
  type        = number
  default     = 1
}
variable "command" {
  description = "Optional command override."
  type        = list(string)
  default     = []
}
variable "environment" {
  description = "Plain, NON-SECRET environment variables."
  type        = map(string)
  default     = {}
}
variable "secrets" {
  description = "Secret environment variables: env var name => Secrets Manager secret ARN."
  type        = map(string)
  default     = {}
}
variable "subnet_ids" {
  description = "Private subnets (module network output subnet_ids)."
  type        = list(string)
}
variable "security_group_ids" {
  description = "Security groups (module network output security_group_id)."
  type        = list(string)
}
variable "enable_service_discovery" {
  description = "Register the service in Cloud Map so others reach it at <name>.<namespace>."
  type        = bool
  default     = true
}
variable "namespace_id" {
  description = "Cloud Map namespace (module network output namespace_id). Required when enable_service_discovery is true."
  type        = string
  default     = null
}
variable "read_only_root_filesystem" {
  description = "Mount the root filesystem read-only. Many off-the-shelf images need write access, so the default is false."
  type        = bool
  default     = false
}
variable "log_retention_days" {
  description = "Log retention in days."
  type        = number
  default     = 365
}
variable "kms_key_arn" {
  description = "Optional KMS key for log encryption."
  type        = string
  default     = null
}
variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}

variable "cpu_architecture" {
  description = "ARM64 (default: images built on Apple Silicon, and Graviton is cheaper) or X86_64."
  type        = string
  default     = "ARM64"
}

variable "target_group_arn" {
  description = "Load balancer target group to register the service in (module alb-load-balancer output target_group_arn, target_type = \"ip\")."
  type        = string
  default     = null
}

variable "config_files" {
  description = "Files written into the container before it starts: absolute path => content. Each file's directory is replaced by a volume holding only the files given for it."
  type        = map(string)
  default     = {}
}

variable "init_image" {
  description = "Image of the init container that writes config_files (needs sh and base64)."
  type        = string
  default     = "public.ecr.aws/docker/library/busybox:1.37"
}

variable "service_connect_namespace" {
  description = "Cloud Map namespace ARN (module vpc-network output namespace_arn) to enable ECS Service Connect: the service is reachable by its bare name and can reach others by theirs. Null disables."
  type        = string
  default     = null
}
