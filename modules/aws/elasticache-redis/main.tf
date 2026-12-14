resource "random_password" "auth" {
  count   = var.transit_encryption ? 1 : 0
  length  = 32
  special = false
}

resource "aws_elasticache_subnet_group" "this" {
  name       = "${var.name}-cache"
  subnet_ids = var.subnet_ids
  tags       = var.tags
}

resource "aws_elasticache_replication_group" "this" {
  replication_group_id       = var.name
  description                = "Cache for ${var.name}"
  engine                     = var.engine
  engine_version             = var.engine_version
  node_type                  = var.node_type
  num_cache_clusters         = local.cluster_mode ? null : var.nodes
  num_node_groups            = local.cluster_mode ? var.shards : null
  replicas_per_node_group    = local.cluster_mode ? var.replicas_per_shard : null
  parameter_group_name       = local.parameter_group
  port                       = 6379
  subnet_group_name          = aws_elasticache_subnet_group.this.name
  security_group_ids         = var.security_group_ids
  at_rest_encryption_enabled = true
  kms_key_id                 = var.kms_key_arn
  transit_encryption_enabled = var.transit_encryption
  auth_token                 = var.transit_encryption ? random_password.auth[0].result : null
  automatic_failover_enabled = local.failover
  multi_az_enabled           = var.multi_az
  snapshot_retention_limit   = var.snapshot_retention_days
  auto_minor_version_upgrade = true
  tags                       = var.tags

  lifecycle {
    precondition {
      condition     = var.multi_az != true || local.failover
      error_message = "multi_az needs automatic failover: nodes > 1 (or replicas_per_shard > 0 with shards)."
    }
  }
}
