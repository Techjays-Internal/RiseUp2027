# Sizing locals for the replication group (main.tf). Cluster mode is used only when shards is set.
locals {
  cluster_mode = var.shards != null
  parameter_group = var.parameter_group_name != null ? var.parameter_group_name : (
    local.cluster_mode ? "default.${var.engine}${split(".", var.engine_version)[0]}.cluster.on" : null
  )
  failover = local.cluster_mode ? var.replicas_per_shard > 0 : var.nodes > 1
  endpoint = local.cluster_mode ? aws_elasticache_replication_group.this.configuration_endpoint_address : aws_elasticache_replication_group.this.primary_endpoint_address
}
