# RDS database (`aws/rds-database`)

RDS instance (PostgreSQL, MySQL or MariaDB) in private subnets: encrypted, generated password, backups, enhanced monitoring, optional Multi-AZ and deletion protection.

## Scaling

All scaling inputs are optional; the defaults keep fixed storage and no replicas.

- **Storage autoscaling**: `max_allocated_storage` (GiB, greater than `allocated_storage`) lets RDS grow storage without downtime.
- **Read scaling**: `read_replica_count` (0-5) read replicas, sized by `replica_instance_class` (default `instance_class`), private, encrypted with the same key and monitored like the primary (output `replica_addresses`).
- **Vertical scaling**: `instance_class`, `storage_type` (for example `gp3`).
- **Insight**: Performance Insights is always on; `performance_insights_retention_days` sets its retention.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | DB instance identifier. |
| `engine` | `string` | `"postgres"` | postgres / mysql / mariadb |
| `engine_version` | `string` | required | Major version, e.g. "19" for PostgreSQL. Use the newest the target supports. |
| `instance_class` | `string` | `"db.t4g.micro"` | Instance class. |
| `allocated_storage` | `number` | `20` | Storage in GiB. |
| `db_name` | `string` | required | Initial database name. |
| `username` | `string` | `"app"` | Master username. |
| `subnet_ids` | `list(string)` | required | Private subnets (module network output subnet_ids). |
| `security_group_ids` | `list(string)` | required | Security groups (module network output security_group_id). |
| `backup_retention_days` | `number` | `7` | Automated backup retention. |
| `multi_az` | `bool` | `false` | Multi-AZ standby (production). |
| `deletion_protection` | `bool` | `true` | Protect against deletion. Set `false` explicitly for disposable dev databases. |
| `skip_final_snapshot` | `bool` | `false` | Skip the final snapshot on destroy (otherwise `<name>-final` is taken). Set `true` explicitly for disposable dev databases. |
| `monitoring_interval` | `number` | `60` | Enhanced monitoring interval in seconds (0 disables). |
| `kms_key_arn` | `string` | `null` | Optional KMS key for storage encryption. |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |
| `max_allocated_storage` | `number` | `null` | Upper limit in GiB for RDS storage autoscaling. Setting it (greater than allocated_storage) lets RDS grow storage automatically; null (default) = fixed allocated_storage. |
| `storage_type` | `string` | `null` | Storage type, e.g. gp3 (null = provider default). |
| `performance_insights_retention_days` | `number` | `null` | Performance Insights retention: 7 (free tier) or a multiple of 31 up to 731 (null = provider default, 7). |
| `read_replica_count` | `number` | `0` | Number of read replicas in the same region (0 = none). Each replica is encrypted, private and monitored like the primary. |
| `replica_instance_class` | `string` | `null` | Instance class of the read replicas (null = instance_class). |

## Outputs

| Name | Description |
|---|---|
| `address` |  |
| `port` |  |
| `db_name` |  |
| `username` |  |
| `password` |  |
| `connection_url` | Full connection URL including credentials. Store it with module secrets (var.values); never pass as plain environment. |
| `replica_addresses` | Hostnames of the read replicas (empty without read_replica_count). |
| `storage_autoscaling` | Whether RDS storage autoscaling is on (max_allocated_storage set). |

## Tests

`tests/scale.tftest.hcl` plans the scaling inputs offline with mock providers (`terraform test`, no emulator or credentials).
