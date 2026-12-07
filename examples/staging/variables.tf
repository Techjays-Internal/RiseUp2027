# Root inputs: where to deploy and what to run. Environment shape is fixed in main.tf.

variable "region" {
  description = "AWS region to deploy into, e.g. eu-west-1. No default: every environment chooses its region explicitly. Availability zones are derived from it."
  type        = string
  validation {
    condition     = can(regex("^[a-z]{2}(-gov)?-[a-z]+-[0-9]$", var.region))
    error_message = "region must be an AWS region name such as us-east-1 or eu-west-1."
  }
}

variable "app" {
  description = "Application name; prefix of every resource name."
  type        = string
  default     = "refapp"
}

variable "image" {
  description = "Container image of the web service."
  type        = string
  default     = "public.ecr.aws/nginx/nginx:1.29-alpine"
}

variable "allowed_cidrs" {
  description = "Client CIDRs allowed to reach the load balancer."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "certificate_arn" {
  description = "ACM certificate ARN for HTTPS on the load balancer; null serves plain HTTP."
  type        = string
  default     = null
}

variable "alb_access_logs_bucket" {
  description = "Existing S3 bucket for load balancer access logs (ELB log-delivery policy, SSE-S3); null disables them."
  type        = string
  default     = null
}
