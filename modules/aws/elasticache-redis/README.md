# ElastiCache Redis (`aws/elasticache-redis`)

ElastiCache Redis replication group in private subnets with encryption at rest and in-transit TLS with an auth token (default).

## Scaling

All scaling inputs are optional; the defaults keep one replication group sized by `node_type` and `nodes`.

- **Replicas**: `nodes` > 1 adds replicas with automatic failover; `multi_az = true` places them in other zones.
- **Cluster mode (sharding)**: `shards` node groups with `replicas_per_shard` replicas each (parameter group `default.<engine><major>.cluster.on` unless `parameter_group_name` is set). Clients must support Redis Cluster; `address` is then the configuration endpoint.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Replication group id. |
| `engine` | `string` | `"redis"` | redis / valkey |
| `engine_version` | `string` | `"7.1"` | Engine version, e.g. "7.1". |
| `node_type` | `string` | `"cache.t4g.micro"` | Node type. |
| `nodes` | `number` | `1` | Number of nodes (>1 enables automatic failover). |
| `transit_encryption` | `bool` | `true` | TLS + AUTH token. Clients must then connect with TLS (rediss://). |
| `snapshot_retention_days` | `number` | `1` | Snapshot retention. |
| `subnet_ids` | `list(string)` | required | Private subnets (module network output subnet_ids). |
| `security_group_ids` | `list(string)` | required | Security groups (module network output security_group_id). |
| `kms_key_arn` | `string` | `null` | Optional KMS key. |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |
| `multi_az` | `bool` | `null` | Place replicas in other availability zones and fail over across zones (needs nodes > 1, or cluster mode). null (default) = provider default (off). |
| `shards` | `number` | `null` | Cluster mode (sharding): number of node groups. null (default) = cluster mode off, nodes decides the size. Clients must support Redis Cluster. |
| `replicas_per_shard` | `number` | `1` | Replicas in each shard when shards is set (0-5). |
| `parameter_group_name` | `string` | `null` | Parameter group (null = the engine default; with shards, default.<engine><major>.cluster.on). |

## Outputs

| Name | Description |
|---|---|
| `address` |  |
| `port` |  |
| `connection_url` | Redis URL including the AUTH token when TLS is on. Store it with module secrets. |

## Tests

`tests/scale.tftest.hcl` plans the scaling inputs offline with mock providers (`terraform test`, no emulator or credentials).
