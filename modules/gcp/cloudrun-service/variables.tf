variable "name" {
  description = "Service name."
  type        = string
}

variable "region" {
  description = "Region. Null (default) uses the provider region."
  type        = string
  default     = null
}

variable "image" {
  description = "Container image reference."
  type        = string
}

variable "args" {
  description = "Optional container arguments."
  type        = list(string)
  default     = []
}

variable "port" {
  description = "Container port."
  type        = number
  default     = 8080
}

variable "cpu" {
  description = "CPU limit, e.g. \"1\"."
  type        = string
  default     = "1"
}

variable "memory" {
  description = "Memory limit, e.g. \"512Mi\"."
  type        = string
  default     = "512Mi"
}

variable "min_instances" {
  description = "Minimum instances (0 scales to zero)."
  type        = number
  default     = 0
}

variable "max_instances" {
  description = "Maximum instances."
  type        = number
  default     = 3
}

variable "concurrency" {
  description = "Maximum concurrent requests per instance."
  type        = number
  default     = 80
}

variable "environment" {
  description = "Plain, NON-SECRET environment variables."
  type        = map(string)
  default     = {}
}

variable "secrets" {
  description = "Secret environment variables: env var name => Secret Manager secret ID (module secretmanager-secrets output secret_ids)."
  type        = map(string)
  default     = {}
}

variable "health_path" {
  description = "HTTP liveness probe path; null disables the probe."
  type        = string
  default     = null
}

variable "ingress" {
  description = "INGRESS_TRAFFIC_INTERNAL_ONLY (default), INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER or INGRESS_TRAFFIC_ALL."
  type        = string
  default     = "INGRESS_TRAFFIC_INTERNAL_ONLY"
  validation {
    condition     = contains(["INGRESS_TRAFFIC_INTERNAL_ONLY", "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER", "INGRESS_TRAFFIC_ALL"], var.ingress)
    error_message = "Invalid ingress setting."
  }
}

variable "allow_unauthenticated" {
  description = "Grant roles/run.invoker to allUsers (public). Off by default."
  type        = bool
  default     = false
}

variable "network" {
  description = "VPC network for direct VPC egress (module vpc-network output network_id)."
  type        = string
  default     = null
}

variable "subnet" {
  description = "Subnet for direct VPC egress (module vpc-network output subnet_id); null disables VPC egress."
  type        = string
  default     = null
}

variable "kms_key_name" {
  description = "Optional CMEK crypto key (module kms-key output key_name)."
  type        = string
  default     = null
}

variable "deletion_protection" {
  description = "Protect the service from deletion. Default true (safe by default); set false explicitly for disposable dev services."
  type        = bool
  default     = true
}

variable "project" {
  description = "Project ID. Defaults to the provider project."
  type        = string
  default     = null
}

variable "labels" {
  description = "Labels applied to every resource that supports them."
  type        = map(string)
  default     = {}
}
