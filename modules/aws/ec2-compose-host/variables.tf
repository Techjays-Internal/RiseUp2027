variable "name" {
  description = "Host name; also the SSM parameter path (/<name>/) the .env is built from."
  type        = string
  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{1,40}$", var.name))
    error_message = "name must be 2-41 lowercase letters, digits or hyphens."
  }
}

variable "vpc_id" {
  description = "VPC (module vpc-network output vpc_id)."
  type        = string
}

variable "subnet_id" {
  description = "Subnet for the host. A public subnet when eip_enabled or associate_public_ip is true."
  type        = string
}

variable "instance_type" {
  description = "Graviton (arm64) instance type; the AMI is the arm64 Amazon Linux 2023 image."
  type        = string
  default     = "t4g.small"
  validation {
    condition     = can(regex("^[a-z][0-9]+g[a-z]*\\.", var.instance_type))
    error_message = "instance_type must be a Graviton (arm64) type such as t4g.small or m7g.large."
  }
}

variable "ami_ssm_parameter" {
  description = "Public SSM parameter that resolves the AMI (arm64 Amazon Linux 2023 by default)."
  type        = string
  default     = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64"
}

variable "root_volume_size" {
  description = "Root volume size in GiB (encrypted gp3). Docker images and build cache live here."
  type        = number
  default     = 30
  validation {
    condition     = var.root_volume_size >= 8 && var.root_volume_size <= 1024
    error_message = "root_volume_size must be between 8 and 1024 GiB."
  }
}

variable "swap_size_gb" {
  description = "Swap file size in GiB (0 disables swap). Builds on small instances need it."
  type        = number
  default     = 4
  validation {
    condition     = var.swap_size_gb >= 0 && var.swap_size_gb <= 64
    error_message = "swap_size_gb must be between 0 and 64."
  }
}

variable "detailed_monitoring" {
  description = "Enable EC2 detailed (1-minute) monitoring."
  type        = bool
  default     = true
}

variable "termination_protection" {
  description = "Enable API termination protection (set true for staging and production)."
  type        = bool
  default     = false
}

variable "eip_enabled" {
  description = "Attach an Elastic IP (stable public address). Requires a public subnet."
  type        = bool
  default     = false
}

variable "associate_public_ip" {
  description = "Give the instance an ephemeral public IP (ignored for addressing when eip_enabled)."
  type        = bool
  default     = false
}

variable "ingress_ports" {
  description = "TCP ports opened to allowed_cidrs. Port 22 is rejected (access is through SSM Session Manager)."
  type        = list(number)
  default     = [80]
  validation {
    condition     = alltrue([for p in var.ingress_ports : p >= 1 && p <= 65535 && p != 22])
    error_message = "ingress_ports must be valid TCP ports and must not include 22 (use SSM Session Manager)."
  }
}

variable "allowed_cidrs" {
  description = "IPv4 CIDRs allowed to reach ingress_ports. 0.0.0.0/0 is rejected unless allow_public is true."
  type        = list(string)
  validation {
    condition     = alltrue([for c in var.allowed_cidrs : can(cidrnetmask(c))])
    error_message = "allowed_cidrs must be IPv4 CIDR blocks."
  }
  validation {
    condition     = var.allow_public || !contains(var.allowed_cidrs, "0.0.0.0/0")
    error_message = "0.0.0.0/0 is not allowed unless allow_public = true."
  }
}

variable "allow_public" {
  description = "Allow 0.0.0.0/0 in allowed_cidrs (a deliberate, reviewed exception)."
  type        = bool
  default     = false
}

variable "bundle_bucket" {
  description = "S3 bucket holding the application source bundle."
  type        = string
}

variable "bundle_key" {
  description = "S3 key of the source bundle (tar.gz). The host may read every object under the key's prefix."
  type        = string
  validation {
    condition     = can(regex("\\.(tar\\.gz|tgz)$", var.bundle_key))
    error_message = "bundle_key must point to a .tar.gz or .tgz archive."
  }
}

variable "compose_workdir" {
  description = "Directory of the compose project inside the bundle (relative to /opt/app), e.g. \"bos-v1.5\" when the bundle root is a parent of the repository. compose_files, the .env and pre/post commands are relative to it."
  type        = string
  default     = "."
  validation {
    condition     = can(regex("^[A-Za-z0-9._/-]+$", var.compose_workdir)) && !strcontains(var.compose_workdir, "..") && !startswith(var.compose_workdir, "/")
    error_message = "compose_workdir must be a relative path of letters, digits, '.', '_', '-' and '/' (no '..', no leading '/')."
  }
}

variable "compose_files" {
  description = "Compose files (relative to compose_workdir), passed as -f in order."
  type        = list(string)
  default     = ["docker-compose.yml"]
  validation {
    condition     = length(var.compose_files) > 0 && alltrue([for f in var.compose_files : can(regex("^[A-Za-z0-9._/-]+$", f)) && !strcontains(f, "..")])
    error_message = "compose_files must be non-empty relative paths of letters, digits, '.', '_', '-' and '/' (no '..')."
  }
}

variable "compose_profiles" {
  description = "Compose profiles to enable (--profile each)."
  type        = list(string)
  default     = []
  validation {
    condition     = alltrue([for p in var.compose_profiles : can(regex("^[A-Za-z0-9._-]+$", p))])
    error_message = "compose_profiles must contain letters, digits, '.', '_' or '-' only."
  }
}

variable "pre_up_commands" {
  description = "Shell commands run in the compose directory before docker compose up (e.g. migrations prep)."
  type        = list(string)
  default     = []
}

variable "post_up_commands" {
  description = "Shell commands run in the compose directory after docker compose up (e.g. seeding)."
  type        = list(string)
  default     = []
}

variable "compose_version" {
  description = "Docker Compose plugin release (GitHub docker/compose), checksum-verified at install."
  type        = string
  default     = "2.32.4"
  validation {
    condition     = can(regex("^[0-9]+\\.[0-9]+\\.[0-9]+$", var.compose_version))
    error_message = "compose_version must be a version such as 2.32.4."
  }
}

variable "buildx_version" {
  description = "Docker Buildx plugin release (GitHub docker/buildx), checksum-verified at install."
  type        = string
  default     = "0.20.1"
  validation {
    condition     = can(regex("^[0-9]+\\.[0-9]+\\.[0-9]+$", var.buildx_version))
    error_message = "buildx_version must be a version such as 0.20.1."
  }
}

variable "kms_key_arn" {
  description = "Customer-managed KMS key: root volume, log group, SecureString parameters and the bundle (module kms-key output key_arn)."
  type        = string
  default     = null
}

variable "cloudwatch_logs_enabled" {
  description = "Ship /var/log/app-bootstrap.log to a CloudWatch log group with the CloudWatch agent."
  type        = bool
  default     = true
}

variable "log_retention_days" {
  description = "Retention of the bootstrap log group."
  type        = number
  default     = 365
}

variable "health_path" {
  description = "Application health path, used in the url output."
  type        = string
  default     = "/"
  validation {
    condition     = startswith(var.health_path, "/")
    error_message = "health_path must start with /."
  }
}

variable "user_data_replace_on_change" {
  description = "Replace the instance when the bootstrap changes. Off by default: the host keeps its volumes; redeploy with `sudo app-deploy` over SSM."
  type        = bool
  default     = false
}

variable "schedule_enabled" {
  description = "Stop and start the host on a weekday schedule with EventBridge Scheduler (dev cost saving)."
  type        = bool
  default     = false
}

variable "schedule_timezone" {
  description = "IANA time zone of the schedule expressions."
  type        = string
  default     = "UTC"
}

variable "schedule_start_expression" {
  description = "Start expression (EventBridge Scheduler cron)."
  type        = string
  default     = "cron(0 8 ? * MON-FRI *)"
}

variable "schedule_stop_expression" {
  description = "Stop expression (EventBridge Scheduler cron)."
  type        = string
  default     = "cron(0 19 ? * MON-FRI *)"
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}

variable "egress_ports" {
  description = "TCP ports the host may reach on the internet (downloads and AWS APIs). All other outbound traffic is denied."
  type        = list(number)
  default     = [443, 80]
  validation {
    condition     = length(var.egress_ports) > 0 && alltrue([for p in var.egress_ports : p >= 1 && p <= 65535])
    error_message = "egress_ports must list at least one TCP port between 1 and 65535."
  }
}
