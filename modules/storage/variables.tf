variable "name" {
  description = "Name prefix, for example \"bos-dev\". The volume is \"<name>-data\"."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,30}$", var.name))
    error_message = "The name must be 3-31 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "availability_zone" {
  description = "AZ of the volume. Must be the host subnet's AZ: EBS volumes attach only within their AZ."
  type        = string
}

variable "size_gb" {
  description = "Size in GB. Holds Docker images, build cache and the Postgres volume; the BOS deploy refuses to build with under 5 GB free."
  type        = number
  default     = 30

  validation {
    condition     = var.size_gb >= 10 && var.size_gb <= 1024
    error_message = "The data volume must be 10-1024 GB."
  }
}

variable "iops" {
  description = "gp3 IOPS (3000 is the free baseline)."
  type        = number
  default     = 3000
}

variable "throughput_mbps" {
  description = "gp3 throughput in MB/s (125 is the free baseline)."
  type        = number
  default     = 125
}

variable "kms_key_arn" {
  description = "KMS key that encrypts the volume. Encryption is always on."
  type        = string
}

variable "snapshot_tag_value" {
  description = "Value of the Snapshot tag the backup module's DLM policy targets."
  type        = string
}

variable "final_snapshot" {
  description = "Take a snapshot when the volume is destroyed (teardown keeps the data, at snapshot cost). Safe default true."
  type        = bool
  default     = true
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
