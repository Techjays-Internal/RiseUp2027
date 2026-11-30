variable "name" {
  description = "Name prefix, for example \"bos-dev\"."
  type        = string
}

variable "snapshot_tag_value" {
  description = "Volumes tagged Snapshot=<this value> are snapshotted (the host module tags its root volume)."
  type        = string
}

variable "daily_time_utc" {
  description = "Daily snapshot time, HH:MM in UTC. Today's prod policy: 21:30 UTC."
  type        = string
  default     = "21:30"

  validation {
    condition     = can(regex("^([01][0-9]|2[0-3]):[0-5][0-9]$", var.daily_time_utc))
    error_message = "The daily_time_utc must be HH:MM."
  }
}

variable "daily_retain_count" {
  description = "Daily snapshots kept. Today's prod policy keeps 7."
  type        = number
  default     = 7
}

variable "enable_frequent" {
  description = "Also snapshot every 4 hours (today's prod policy: from 01:30 UTC, keep 12, tagged Purpose=4h)."
  type        = bool
  default     = false
}

variable "frequent_retain_count" {
  description = "Four-hourly snapshots kept."
  type        = number
  default     = 12
}

variable "permissions_boundary_arn" {
  description = "Permissions boundary for the DLM role. Null: none."
  type        = string
  default     = null
}

variable "tags" {
  description = "Extra tags."
  type        = map(string)
  default     = {}
}
