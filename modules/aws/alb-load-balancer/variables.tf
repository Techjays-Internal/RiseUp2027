variable "name" {
  description = "Load balancer name (max 32 characters are used)."
  type        = string
}

variable "vpc_id" {
  description = "VPC (module vpc-network output vpc_id)."
  type        = string
}

variable "subnet_ids" {
  description = "Subnets in at least two availability zones. Public subnets when internet_facing is true."
  type        = list(string)
}

variable "internet_facing" {
  description = "Expose the load balancer to the internet. Default is internal only."
  type        = bool
  default     = false
}

variable "allowed_cidrs" {
  description = "Client CIDRs allowed to reach the listener. For an internet-facing ALB this is usually [\"0.0.0.0/0\"]; keep it narrow otherwise."
  type        = list(string)
  default     = []
}

variable "certificate_arn" {
  description = "ACM certificate ARN. When set, HTTPS (TLS 1.2+) serves traffic and HTTP redirects to HTTPS."
  type        = string
  default     = null
}

variable "target_type" {
  description = "ip (ECS awsvpc tasks) or instance (EC2)."
  type        = string
  default     = "ip"
  validation {
    condition     = contains(["ip", "instance"], var.target_type)
    error_message = "target_type must be ip or instance."
  }
}

variable "target_port" {
  description = "Port the targets listen on."
  type        = number
}

variable "target_ids" {
  description = "Static targets to register (instance IDs or IPs). ECS services register themselves instead."
  type        = list(string)
  default     = []
}

variable "health_check_path" {
  description = "HTTP path the target group health check calls."
  type        = string
  default     = "/"
}

variable "access_logs_bucket" {
  description = "S3 bucket for access logs (module s3-bucket). Null disables access logs; set it in every non-test environment."
  type        = string
  default     = null
}

variable "deletion_protection" {
  description = "Protect the load balancer from deletion. Disable only for disposable environments and tests."
  type        = bool
  default     = true
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
