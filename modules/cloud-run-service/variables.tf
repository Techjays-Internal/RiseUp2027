variable "project_id" {
  description = "GCP project for the service."
  type        = string
}

variable "name" {
  description = "Service name."
  type        = string
}

variable "region" {
  description = "Service region."
  type        = string
}

variable "image" {
  description = "Initial container image. Later rollouts come from CI and are ignored by Terraform."
  type        = string
}

variable "port" {
  description = "Port the container listens on."
  type        = number
  default     = 8080
}

variable "cpu" {
  description = "CPU limit, for example \"1\"."
  type        = string
  default     = "1"
}

variable "memory" {
  description = "Memory limit, for example \"512Mi\"."
  type        = string
  default     = "512Mi"
}

variable "min_instances" {
  description = "Instances kept warm. Above 0 is billed while idle."
  type        = number
  default     = 0
}

variable "max_instances" {
  description = "Upper bound on instances, which also caps cost."
  type        = number
  default     = 3
}

variable "concurrency" {
  description = "Requests one instance handles at once."
  type        = number
  default     = 80
}

variable "request_timeout_seconds" {
  description = "Request timeout."
  type        = number
  default     = 300
}

variable "service_account_email" {
  description = "Runtime service account."
  type        = string
}

variable "subnet_id" {
  description = "Subnet for Direct VPC egress, needed to reach a private Cloud SQL. Null for none."
  type        = string
  default     = null
}

variable "env" {
  description = "Plain environment variables. Never put secrets here."
  type        = map(string)
  default     = {}
}

variable "secret_env" {
  description = "Environment variable name to Secret Manager secret ID. The secret must have a version before deploy."
  type        = map(string)
  default     = {}
}

variable "health_check_path" {
  description = "HTTP path for the startup probe. Null uses Cloud Run's default TCP check."
  type        = string
  default     = null
}

variable "ingress" {
  description = "INGRESS_TRAFFIC_ALL, INGRESS_TRAFFIC_INTERNAL_ONLY or INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER."
  type        = string
  default     = "INGRESS_TRAFFIC_ALL"
}

variable "allow_unauthenticated" {
  description = "Grant allUsers the invoker role, making the URL public."
  type        = bool
  default     = false
}

variable "deletion_protection" {
  description = "Block deletion through Terraform."
  type        = bool
  default     = true
}

variable "labels" {
  description = "Labels applied to the service."
  type        = map(string)
  default     = {}
}
