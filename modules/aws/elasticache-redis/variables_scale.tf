# Scaling inputs. Every default keeps the module's earlier behaviour: one replication group
# without cluster mode, sized by node_type and nodes.

variable "multi_az" {
  description = "Place replicas in other availability zones and fail over across zones (needs nodes > 1, or cluster mode). null (default) = provider default (off)."
  type        = bool
  default     = null
}

variable "shards" {
  description = "Cluster mode (sharding): number of node groups. null (default) = cluster mode off, nodes decides the size. Clients must support Redis Cluster."
  type        = number
  default     = null
  validation {
    condition     = var.shards == null || try(var.shards >= 1 && var.shards <= 500, false)
    error_message = "shards must be between 1 and 500."
  }
}

variable "replicas_per_shard" {
  description = "Replicas in each shard when shards is set (0-5)."
  type        = number
  default     = 1
  validation {
    condition     = var.replicas_per_shard >= 0 && var.replicas_per_shard <= 5
    error_message = "replicas_per_shard must be between 0 and 5."
  }
}

variable "parameter_group_name" {
  description = "Parameter group (null = the engine default; with shards, default.<engine><major>.cluster.on)."
  type        = string
  default     = null
}
