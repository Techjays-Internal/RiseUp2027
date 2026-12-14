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
  description = "Existing security groups for the tasks (e.g. module network output security_group_id). May be empty when create_security_group is true; the service needs at least one."
  type        = list(string)
  default     = []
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
  description = "Mount the root filesystem read-only. Many off-the-shelf images need write access, so the default is false; give such images writable_paths instead of turning it off."
  type        = bool
  default     = false
}

variable "writable_paths" {
  description = "Absolute container paths that stay writable when read_only_root_filesystem is true (e.g. [\"/tmp\"]): each gets an empty task-local volume that lives as long as the task."
  type        = list(string)
  default     = []
  validation {
    condition     = alltrue([for p in var.writable_paths : startswith(p, "/") && p != "/"])
    error_message = "writable_paths must be absolute paths other than \"/\"."
  }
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
  # Pinned by digest (multi-arch index of busybox 1.37 on ECR Public) so the init container cannot change under a tag.
  default = "public.ecr.aws/docker/library/busybox:1.37@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec"
}

variable "service_connect_namespace" {
  description = "Cloud Map namespace ARN (module vpc-network output namespace_arn) to enable ECS Service Connect: the service is reachable by its bare name and can reach others by theirs. Null disables."
  type        = string
  default     = null
}

variable "task_policy_statements" {
  description = "Extra least-privilege IAM statements for the task role (the application's own AWS permissions), e.g. [{ Effect = \"Allow\", Action = [\"bedrock:InvokeModel\"], Resource = [<model ARNs>] }]. Rejected: wildcard actions, Allow on Resource = \"*\", NotAction/NotResource and iam:PassRole."
  type        = list(any)
  default     = []
  validation {
    condition = alltrue([
      for s in var.task_policy_statements :
      !contains(flatten([try(s.Action, [])]), "*") && alltrue([for a in flatten([try(s.Action, [])]) : !endswith(a, ":*")])
    ])
    error_message = "task_policy_statements must name specific actions (no \"*\" or \"service:*\")."
  }
  validation {
    condition = alltrue([
      for s in var.task_policy_statements :
      try(s.Effect, "Allow") != "Allow" || !contains(flatten([try(s.Resource, [])]), "*")
    ])
    error_message = "task_policy_statements must name the resources they allow (no Resource = \"*\")."
  }
  validation {
    condition = alltrue([
      for s in var.task_policy_statements :
      try(s.NotAction, null) == null && try(s.NotResource, null) == null
    ])
    error_message = "task_policy_statements must not use NotAction or NotResource (they grant everything not listed)."
  }
  validation {
    condition = alltrue([
      for s in var.task_policy_statements : alltrue([
        for a in flatten([try(s.Action, [])]) :
        lower(a) != "iam:passrole" && !(startswith(lower(a), "iam:") && strcontains(a, "*"))
      ])
    ])
    error_message = "task_policy_statements must not grant iam:PassRole (or iam wildcards): the application must not hand roles to other services."
  }
}

# ---- Optional per-service security group (off by default: the caller's security_group_ids are used).

variable "create_security_group" {
  description = "Create a security group for this service only: ingress on port from ingress_from_security_group_ids, egress only as listed in egress_rules. It is added to security_group_ids. Needs vpc_id."
  type        = bool
  default     = false
}

variable "vpc_id" {
  description = "VPC of the service (module vpc-network output vpc_id). Required when create_security_group is true."
  type        = string
  default     = null
}

variable "ingress_from_security_group_ids" {
  description = "Security groups allowed to reach the service port (e.g. the load balancer's or a calling service's security_group_id). Used only with create_security_group; empty = no ingress at all."
  type        = list(string)
  default     = []
}

variable "egress_rules" {
  description = "Outbound TCP rules of the created security group: { description, port, cidr_ipv4 or security_group_id }. Default: HTTPS (443) only, which Fargate needs to pull images and ship logs through the NAT gateway. Used only with create_security_group."
  type = list(object({
    description       = string
    port              = number
    cidr_ipv4         = optional(string)
    security_group_id = optional(string)
  }))
  default = [{ description = "HTTPS: image pull, logs, AWS APIs", port = 443, cidr_ipv4 = "0.0.0.0/0" }]
  validation {
    condition     = alltrue([for r in var.egress_rules : (r.cidr_ipv4 == null) != (r.security_group_id == null)])
    error_message = "each egress rule needs exactly one of cidr_ipv4 or security_group_id."
  }
}
