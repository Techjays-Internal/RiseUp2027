variable "name" {
  description = "Endpoint name (also the prefix of the model, endpoint configuration, role and log group)."
  type        = string
  validation {
    condition     = can(regex("^[a-zA-Z0-9](-*[a-zA-Z0-9]){0,49}$", var.name))
    error_message = "name must be 1-50 letters, digits and hyphens, starting and ending with a letter or digit."
  }
}

variable "model_image" {
  description = "Inference container image implementing the SageMaker hosting contract (serves GET /ping and POST /invocations on port 8080). An ECR image in the account is pulled with a role scoped to that repository."
  type        = string
}

variable "model_data_url" {
  description = "Optional S3 URL of the model artefact (s3://bucket/key.tar.gz), unpacked into /opt/ml/model. Null when the weights are baked into the image."
  type        = string
  default     = null
  validation {
    condition     = var.model_data_url == null || can(regex("^s3://[^/]+/.+", var.model_data_url))
    error_message = "model_data_url must be an s3://bucket/key URL."
  }
}

variable "environment" {
  description = "Plain, NON-SECRET environment variables of the inference container."
  type        = map(string)
  default     = {}
}

variable "instance_type" {
  description = "Instance type of the production variant (e.g. ml.m5.large; ml.g5.xlarge for GPU)."
  type        = string
  default     = "ml.m5.large"
  validation {
    condition     = startswith(var.instance_type, "ml.")
    error_message = "instance_type must be a SageMaker instance type (ml.*)."
  }
}

variable "initial_instance_count" {
  description = "Instances of the production variant at creation (and the autoscaling minimum when autoscaling_min_count is null)."
  type        = number
  default     = 1
  validation {
    condition     = var.initial_instance_count >= 1
    error_message = "initial_instance_count must be at least 1."
  }
}

variable "kms_key_arn" {
  description = "KMS key that encrypts the ML storage volume of the instances and the log group (module kms-key output key_arn). Set it in every non-test environment. Instance types with only NVMe instance storage (e.g. ml.m5d.*, ml.g4dn.*) reject a volume key: use null for those."
  type        = string
  default     = null
}

variable "enable_network_isolation" {
  description = "Block all outbound network access from the inference container (SageMaker still downloads model_data_url for it). Turn off only for containers that must call other services."
  type        = bool
  default     = true
}

variable "subnet_ids" {
  description = "Private subnets to run the model in (module vpc-network output subnet_ids). Empty = SageMaker-managed network."
  type        = list(string)
  default     = []
}

variable "security_group_ids" {
  description = "Security groups of the model's network interfaces; required when subnet_ids is set."
  type        = list(string)
  default     = []
}

variable "container_startup_health_check_timeout_in_seconds" {
  description = "Seconds SageMaker waits for GET /ping to succeed after the container starts (60-3600); raise it for large models."
  type        = number
  default     = 600
  validation {
    condition     = var.container_startup_health_check_timeout_in_seconds >= 60 && var.container_startup_health_check_timeout_in_seconds <= 3600
    error_message = "container_startup_health_check_timeout_in_seconds must be between 60 and 3600."
  }
}

variable "log_retention_days" {
  description = "Retention of the endpoint log group /aws/sagemaker/Endpoints/<name>."
  type        = number
  default     = 365
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}

# ---- Autoscaling (off by default: a fixed initial_instance_count, no scaling resources).

variable "autoscaling_max_count" {
  description = "Maximum instance count. Setting it turns on target tracking on invocations per instance; null (default) = no autoscaling."
  type        = number
  default     = null
  validation {
    condition     = var.autoscaling_max_count == null || try(var.autoscaling_max_count >= 1, false)
    error_message = "autoscaling_max_count must be at least 1."
  }
}

variable "autoscaling_min_count" {
  description = "Minimum instance count when autoscaling is on (null = initial_instance_count)."
  type        = number
  default     = null
}

variable "autoscaling_invocations_per_instance" {
  description = "Target invocations per instance per minute (SageMakerVariantInvocationsPerInstance) for the target-tracking policy. Measure the model's throughput and set about half of it."
  type        = number
  default     = 100
}

variable "autoscaling_scale_in_cooldown" {
  description = "Seconds after a scale-in before another scale-in."
  type        = number
  default     = 300
}

variable "autoscaling_scale_out_cooldown" {
  description = "Seconds after a scale-out before another scale-out."
  type        = number
  default     = 60
}
