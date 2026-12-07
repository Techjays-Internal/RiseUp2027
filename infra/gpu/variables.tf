variable "aws_account_id" {
  description = "The sandbox account. The provider refuses to run anywhere else."
  type        = string
  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id)) && var.aws_account_id != "851725643801"
    error_message = "Must be a 12-digit sandbox account ID, never BOS production."
  }
}

variable "region" {
  description = "AWS region. us-east-1 matches where BOS runs today and has the widest G5 capacity."
  type        = string
  default     = "us-east-1"
}

variable "availability_zone" {
  description = "AZ for the subnet. Pinned so a change in AWS's AZ list never replaces the host. Not every AZ offers every GPU type."
  type        = string
  default     = "us-east-1a"
}

variable "env" {
  description = "Environment tag. Serving sits beside BOS staging."
  type        = string
  default     = "staging"
}

variable "name" {
  description = "Resource name prefix."
  type        = string
  default     = "bos-llm"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.name))
    error_message = "Lowercase letters, digits and hyphens, 2-21 characters."
  }
}

variable "vpc_cidr" {
  description = "CIDR for the serving VPC."
  type        = string
  default     = "10.52.0.0/16"
}

variable "instance_type" {
  description = "GPU instance. g5.xlarge = 1x A10G 24 GB, 4 vCPU, 16 GB RAM, about $1.01/h on demand in us-east-1."
  type        = string
  default     = "g5.xlarge"
  validation {
    condition     = can(regex("^(g4dn|g5|g6|g6e)\\.", var.instance_type))
    error_message = "Use an NVIDIA G-family type (g4dn, g5, g6, g6e). Serving runs x86 CUDA images."
  }
}

variable "ami_ssm_parameter" {
  description = "Public SSM parameter that resolves to the AWS Deep Learning Base AMI (NVIDIA driver, Docker, NVIDIA container toolkit). Looked up, never hard-coded."
  type        = string
  default     = "/aws/service/deeplearning/ami/x86_64/base-oss-nvidia-driver-gpu-ubuntu-22.04/latest/ami-id"
}

variable "root_volume_gb" {
  description = "Root disk. Holds the vLLM and training images (~25 GB), the model cache (~16 GB) and adapters."
  type        = number
  default     = 200
}

variable "artifact_bucket" {
  description = "Artifacts bucket from infra/bootstrap. The host may read and write only under w2/."
  type        = string
}

variable "alert_emails" {
  description = "Who gets alarm and budget mail."
  type        = list(string)
  default     = []
}

variable "monthly_budget_usd" {
  description = "Account budget for the GPU week. Alerts at 50, 80 and 100 percent actual, and 100 percent forecast."
  type        = number
  default     = 100
}

variable "nightly_stop" {
  description = "Stop the GPU host every night so a forgotten host costs one evening, not a week."
  type        = bool
  default     = true
}

variable "nightly_stop_cron" {
  description = "When to stop the host (EventBridge Scheduler cron, evaluated in Asia/Kolkata)."
  type        = string
  default     = "cron(0 22 * * ? *)"
}
