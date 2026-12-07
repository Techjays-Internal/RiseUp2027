# secretmanager-secrets (`gcp/secretmanager-secrets`)

Secret Manager secrets: randomly generated or provided values, CMEK, user-managed replication.

## Region

`location` has no hard-coded default. When it is null the module uses the region configured on the `google`
provider (`data.google_client_config`), so generated roots, whose `providers.tf` always sets `region`, need no
extra input. Set `location` explicitly to place this resource in another region. Pass the same value as `kms-key` `location` when the key is used for CMEK (keys must be co-located). If neither is set,
plan fails on `coalesce` (no region).

## Usage

```hcl
module "secretmanager_secrets" {
  source = "../../modules/gcp/secretmanager-secrets"
  # ... required inputs below ...
  # location = "europe-west1" # optional; defaults to the provider region
}
```

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `prefix` | `string` | required | Secret ID prefix, e.g. <app>-<env>. Secret IDs are <prefix>-<key>. |
| `generated` | `map(object({ length = number, special = bool }))` | `{}` | Secrets to generate randomly: key => { length, special }. |
| `values` | `map(string)` | `{}` | Secrets with a value composed elsewhere (e.g. connection URLs): key => value. |
| `location` | `string` | `null` | Replica location (must match the CMEK key location). Null (default) uses the provider region. |
| `kms_key_name` | `string` | `null` | Optional CMEK crypto key (module kms-key output key_name). |
| `project` | `string` | `null` | Project ID. Defaults to the provider project. |
| `labels` | `map(string)` | `{}` | Labels applied to every resource that supports them. |

## Outputs

| Name | Description |
|---|---|
| `ids` | Secret key => secret resource ID (projects/<p>/secrets/<id>). |
| `secret_ids` | Secret key => short secret ID, for Cloud Run secret environment references. |
| `generated_values` | Generated secret values, for composing connection strings. |

## Tests

`terraform test` in this directory runs against the local floci-gcp emulator (`make module-test-gcp`).
