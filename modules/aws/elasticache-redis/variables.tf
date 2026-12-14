variable "name" {
  description = "Replication group id."
  type        = string
}
variable "engine" {
  description = "redis | valkey"
  type        = string
  default     = "redis"
}
variable "engine_version" {
  description = "Engine version, e.g. \"7.1\"."
  type        = string
  default     = "7.1"
}
variable "node_type" {
  description = "Node type."
  type        = string
  default     = "cache.t4g.micro"
}
variable "nodes" {
  description = "Number of nodes (>1 enables automatic failover)."
  type        = number
  default     = 1
}
variable "transit_encryption" {
  description = "TLS + AUTH token. Clients must then connect with TLS (rediss://)."
  type        = bool
  default     = true
}
variable "snapshot_retention_days" {
  description = "Snapshot retention."
  type        = number
  default     = 1
}
variable "subnet_ids" {
  description = "Private subnets (module network output subnet_ids)."
  type        = list(string)
}
variable "security_group_ids" {
  description = "Security groups (module network output security_group_id)."
  type        = list(string)
}
variable "kms_key_arn" {
  description = "Optional KMS key."
  type        = string
  default     = null
}
variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default     = {}
}
