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
  description = "Client IPv4 CIDRs allowed to reach the listener. Empty (default) admits nobody. Keep it to the clients that need access (e.g. operator addresses supplied at deploy time); use [\"0.0.0.0/0\"] only for a deliberately public endpoint, or cloudfront_only behind CloudFront."
  type        = list(string)
  default     = []
  validation {
    condition     = alltrue([for c in var.allowed_cidrs : can(cidrnetmask(c))])
    error_message = "allowed_cidrs must be IPv4 CIDR blocks such as 203.0.113.10/32."
  }
}

variable "cloudfront_only" {
  description = "Accept listener traffic only from CloudFront (AWS-managed prefix list com.amazonaws.global.cloudfront.origin-facing) instead of allowed_cidrs. Use behind a cloudfront-distribution: viewers get HTTPS from CloudFront even without a domain and cannot bypass it."
  type        = bool
  default     = false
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
  description = "HTTP path the target group health check calls: a cheap liveness route of the application (for example /health/liveliness for LiteLLM), not a page that renders documentation or calls dependencies."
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
