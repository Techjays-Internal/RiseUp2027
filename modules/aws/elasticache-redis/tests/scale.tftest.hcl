# Offline plan tests of the scaling inputs (mock providers: no emulator or credentials needed).
mock_provider "aws" {}
mock_provider "random" {}

variables {
  name               = "shop-cache"
  subnet_ids         = ["subnet-a", "subnet-b"]
  security_group_ids = ["sg-1"]
}

run "defaults_single_node_no_cluster_mode" {
  command = plan
  assert {
    condition     = aws_elasticache_replication_group.this.num_cache_clusters == 1 && aws_elasticache_replication_group.this.automatic_failover_enabled == false
    error_message = "defaults must stay one node without failover"
  }
}

run "replicas_across_zones" {
  command = plan
  variables {
    nodes    = 3
    multi_az = true
  }
  assert {
    condition     = aws_elasticache_replication_group.this.num_cache_clusters == 3 && aws_elasticache_replication_group.this.automatic_failover_enabled && aws_elasticache_replication_group.this.multi_az_enabled
    error_message = "three nodes with Multi-AZ failover expected"
  }
}

run "cluster_mode" {
  command = plan
  variables {
    shards             = 3
    replicas_per_shard = 1
  }
  assert {
    condition     = aws_elasticache_replication_group.this.num_node_groups == 3 && aws_elasticache_replication_group.this.replicas_per_node_group == 1
    error_message = "cluster mode sizing not applied"
  }
  assert {
    condition     = aws_elasticache_replication_group.this.parameter_group_name == "default.redis7.cluster.on"
    error_message = "cluster mode needs the cluster.on parameter group"
  }
}

run "multi_az_without_replicas_is_rejected" {
  command = plan
  variables {
    multi_az = true
  }
  expect_failures = [aws_elasticache_replication_group.this]
}
