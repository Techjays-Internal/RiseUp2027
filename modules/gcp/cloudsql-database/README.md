# cloudsql-database (`gcp/cloudsql-database`)

Cloud SQL (PostgreSQL or MySQL): private IP when a network is given, SSL-only connections, backups with point-in-time recovery, audit-friendly flags, CMEK, password in Secret Manager.

PostgreSQL flags set by default (CIS GCP benchmark): `log_checkpoints`, `log_connections`, `log_disconnections`, `log_lock_waits`, `log_hostname` on; `log_min_messages` and `log_min_error_statement` at `error`; `log_statement = ddl`; `log_temp_files = 0`; `log_min_duration_statement = -1`; pgAudit on. MySQL: `local_infile` off, `skip_show_database` on. Any of them can be overridden through `database_flags`.

## Region

`region` has no hard-coded default. When it is null the module uses the region configured on the `google`
provider (`data.google_client_config`), so generated roots, whose `providers.tf` always sets `region`, need no
extra input. Set `region` explicitly to place this resource in another region. Pass the same value as `kms-key` `location` when the key is used for CMEK (keys must be co-located). If neither is set,
plan fails on `coalesce` (no region).

## Usage

```hcl
module "cloudsql_database" {
  source = "../../modules/gcp/cloudsql-database"
  # ... required inputs below ...
  # region = "europe-west1" # optional; defaults to the provider region
}
```

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Instance name. |
| `region` | `string` | `null` | Region. Null (default) uses the provider region. |
| `database_version` | `string` | `"POSTGRES_18"` | POSTGRES_<n> or MYSQL_<n>. Default POSTGRES_18 (newest supported by the local emulator). |
| `tier` | `string` | `"db-custom-1-3840"` | Machine tier. |
| `high_availability` | `bool` | `false` | Regional (HA) instance (production). |
| `database` | `string` | required | Initial database name. |
| `username` | `string` | `"app"` | Application user name. |
| `private_network` | `string` | `null` | VPC self link for private IP (module vpc-network output network_self_link, with private_service_access). Null on the local emulator. |
| `backup_retention_count` | `number` | `7` | Number of automated backups kept. |
| `database_flags` | `map(string)` | `{}` | Extra database flags (merged over the secure defaults). |
| `kms_key_name` | `string` | `null` | Optional CMEK crypto key (module kms-key output key_name). |
| `deletion_protection` | `bool` | `true` | Protect the instance from deletion. Keep true outside development. |
| `project` | `string` | `null` | Project ID. Defaults to the provider project. |
| `labels` | `map(string)` | `{}` | Labels applied to every resource that supports them. |

## Outputs

| Name | Description |
|---|---|
| `connection_name` | Instance connection name (project:region:instance). |
| `private_address` | Private IP address (empty without a private network). |
| `address` | Address clients use (private IP when configured, otherwise the first IP). |
| `database` | Database name. |
| `username` | Application user. |
| `password_secret_id` | Secret Manager secret ID holding the password. |
| `password` | Application user password. |
| `connection_url` | Connection URL with credentials. Store it with module secretmanager-secrets; never pass as plain environment. |

## Tests

`terraform test` in this directory runs against the local floci-gcp emulator (`make module-test-gcp`).
