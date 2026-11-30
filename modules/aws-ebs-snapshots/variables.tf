variable "name" {
  description = "Name prefix, for example bos-staging."
  type        = string
}

variable "target_tag" {
  description = "Volumes tagged Snapshot=<this> are snapshotted (aws-compose-host output snapshot_tag)."
  type        = string
}

variable "daily_time_utc" {
  description = "Daily snapshot time, HH:MM UTC."
  type        = string
  default     = "21:30"
}

variable "daily_keep" {
  description = "Daily snapshots kept."
  type        = number
  default     = 7
}

variable "four_hourly_keep" {
  description = "4-hourly snapshots kept; 0 turns the 4-hourly schedule off (dev)."
  type        = number
  default     = 0
}

variable "tags" {
  description = "Tags for every resource."
  type        = map(string)
  default     = {}
}
