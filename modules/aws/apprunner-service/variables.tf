variable "name" {
  description = "Service name (4-32 characters; also names the roles and the auto scaling configuration)."
  type        = string
  validation {
    condition     = can(regex("^[A-Za-z0-9][A-Za-z0-9_-]{3,31}$", var.name))
    error_message = "name must be 4-32 letters, digits, '-' or '_', starting with a letter or digit."
  }
}

variable "image_identifier" {
  description = "ECR image URI with a tag or digest, e.g. <registry>/<repo>:<tag> (module ecr-repository output repository_url)."
  type        = string
  validation {
    condition     = can(regex("^[0-9]{12}\\.dkr\\.ecr\\.[a-z0-9-]+\\.amazonaws\\.com(\\.cn)?/[a-z0-9._/-]+(:[A-Za-z0-9._-]+|@sha256:[0-9a-f]{64})$", var.image_identifier))
    error_message = "image_identifier must be a private ECR image URI with a tag or sha256 digest."
  }
}

variable "port" {
  description = "Port the container listens on."
  type        = number
  default     = 3000
  validation {
    condition     = var.port >= 1 && var.port <= 65535
    error_message = "port must be between 1 and 65535."
  }
}

variable "start_command" {
  description = "Override of the image's start command (null keeps the image default)."
  type        = string
  default     = null
}

variable "cpu" {
  description = "vCPU units per instance (256, 512, 1024, 2048 or 4096)."
  type        = number
  default     = 1024
  validation {
    condition     = contains([256, 512, 1024, 2048, 4096], var.cpu)
    error_message = "cpu must be one of 256, 512, 1024, 2048, 4096."
  }
}

variable "memory" {
  description = "Memory in MB per instance (512 to 12288, valid for the chosen cpu)."
  type        = number
  default     = 2048
  validation {
    condition     = contains([512, 1024, 2048, 3072, 4096, 6144, 8192, 10240, 12288], var.memory)
    error_message = "memory must be one of 512, 1024, 2048, 3072, 4096, 6144, 8192, 10240, 12288."
  }
}

variable "runtime_environment_variables" {
  description = "Plain (non-secret) environment variables. Keys ending in SECRET, PASSWORD, TOKEN or KEY are rejected unless listed in plaintext_env_allowlist; pass secrets in runtime_environment_secrets."
  type        = map(string)
  default     = {}
  validation {
    condition = alltrue([
      for k in keys(var.runtime_environment_variables) :
      !can(regex("(?i)(secret|password|token|key)$", k)) || contains(var.plaintext_env_allowlist, k)
    ])
    error_message = "runtime_environment_variables has a key that looks secret (ends in SECRET, PASSWORD, TOKEN or KEY): pass it as a Secrets Manager or SSM ARN in runtime_environment_secrets, or list a genuinely public key in plaintext_env_allowlist."
  }
}

variable "plaintext_env_allowlist" {
  description = "Keys allowed in runtime_environment_variables despite a secret-looking name (e.g. a public publishable key)."
  type        = list(string)
  default     = []
}

variable "runtime_environment_secrets" {
  description = "Secret environment variables: name => Secrets Manager secret ARN or SSM parameter ARN. The instance role may read only these ARNs."
  type        = map(string)
  default     = {}
  validation {
    condition     = alltrue([for v in values(var.runtime_environment_secrets) : can(regex("^arn:aws[a-z-]*:(secretsmanager:[a-z0-9-]+:[0-9]{12}:secret:|ssm:[a-z0-9-]+:[0-9]{12}:parameter/)", v))])
    error_message = "runtime_environment_secrets values must be Secrets Manager secret ARNs or SSM parameter ARNs."
  }
}

variable "health_check_path" {
  description = "HTTP health check path."
  type        = string
  default     = "/"
  validation {
    condition     = startswith(var.health_check_path, "/")
    error_message = "health_check_path must start with /."
  }
}

variable "health_check_interval" {
  description = "Seconds between health checks (1-20)."
  type        = number
  default     = 10
}

variable "health_check_timeout" {
  description = "Health check timeout in seconds (1-20)."
  type        = number
  default     = 5
}

variable "healthy_threshold" {
  description = "Consecutive successes before an instance is healthy (1-20)."
  type        = number
  default     = 1
}

variable "unhealthy_threshold" {
  description = "Consecutive failures before an instance is unhealthy (1-20)."
  type        = number
  default     = 5
}

variable "min_size" {
  description = "Minimum provisioned instances (1-25)."
  type        = number
  default     = 1
}

variable "max_size" {
  description = "Maximum instances (1-25)."
  type        = number
  default     = 3
  validation {
    condition     = var.max_size >= 1 && var.max_size <= 25 && var.max_size >= var.min_size
    error_message = "max_size must be between min_size and 25."
  }
}

variable "max_concurrency" {
  description = "Concurrent requests per instance before scaling out (1-200)."
  type        = number
  default     = 100
  validation {
    condition     = var.max_concurrency >= 1 && var.max_concurrency <= 200
    error_message = "max_concurrency must be between 1 and 200."
  }
}

variable "auto_deployments_enabled" {
  description = "Redeploy automatically when the image tag is pushed again."
  type        = bool
  default     = false
}

variable "publicly_accessible" {
  description = "Public endpoint. Default false (private: reachable only through a VPC interface endpoint); set true explicitly for a public service, ideally with waf_web_acl_arn."
  type        = bool
  default     = false
}

variable "vpc_connector_arn" {
  description = "VPC connector for outbound traffic to private resources (e.g. a database). Null uses the default public egress."
  type        = string
  default     = null
}

variable "kms_key_arn" {
  description = "Customer-managed KMS key: encrypts the service's stored source and decrypts the given secrets (module kms-key output key_arn). Changing it replaces the service."
  type        = string
  default     = null
}

variable "observability_enabled" {
  description = "Create an observability configuration with AWS X-Ray tracing."
  type        = bool
  default     = false
}

variable "waf_web_acl_arn" {
  description = "Regional WAFv2 web ACL to associate (the only way to IP-restrict a public App Runner endpoint)."
  type        = string
  default     = null
}

variable "additional_instance_policy_arns" {
  description = "Extra managed policies for the instance role (application AWS API access)."
  type        = list(string)
  default     = []
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
