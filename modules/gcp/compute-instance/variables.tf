variable "name" {
  description = "Instance name."
  type        = string
}

variable "zone" {
  description = "Zone. Null (default) uses the provider zone, else the first available zone of the provider region."
  type        = string
  default     = null
}

variable "machine_type" {
  description = "Machine type."
  type        = string
  default     = "e2-small"
}

variable "image" {
  description = "Container image the VM runs."
  type        = string
}

variable "environment" {
  description = "Plain, NON-SECRET environment variables for the container."
  type        = map(string)
  default     = {}
}

variable "boot_image" {
  description = "Boot image (Container-Optimized OS)."
  type        = string
  default     = "cos-cloud/cos-stable"
}

variable "disk_size_gb" {
  description = "Boot disk size in GB."
  type        = number
  default     = 20
}

variable "subnet" {
  description = "Subnet (module vpc-network output subnet_id)."
  type        = string
}

variable "external_ip" {
  description = "Attach an ephemeral external IP. Off by default."
  type        = bool
  default     = false
}

variable "network_tags" {
  description = "Network tags for firewall targeting."
  type        = list(string)
  default     = []
}

variable "kms_key_name" {
  description = "Optional CMEK crypto key for the boot disk (module kms-key output key_name)."
  type        = string
  default     = null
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
