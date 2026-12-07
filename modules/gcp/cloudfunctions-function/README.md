# cloudfunctions-function (`gcp/cloudfunctions-function`)

Cloud Functions (2nd gen): source from GCS, dedicated service account, internal-only ingress, secrets from Secret Manager, CMEK.

## Region

`region` has no hard-coded default. When it is null the module uses the region configured on the `google`
provider (`data.google_client_config`), so generated roots, whose `providers.tf` always sets `region`, need no
extra input. Set `region` explicitly to place this resource in another region. Pass the same value as `kms-key` `location` when the key is used for CMEK (keys must be co-located). If neither is set,
plan fails on `coalesce` (no region).

## Usage

```hcl
module "cloudfunctions_function" {
  source = "../../modules/gcp/cloudfunctions-function"
  # ... required inputs below ...
  # region = "europe-west1" # optional; defaults to the provider region
}
```

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Function name. |
| `region` | `string` | `null` | Region. Null (default) uses the provider region. |
| `runtime` | `string` | required | Runtime, e.g. python313, nodejs22, go124. |
| `entry_point` | `string` | required | Function entry point. |
| `source_bucket` | `string` | required | Bucket holding the source archive (module gcs-bucket output name). |
| `source_object` | `string` | required | Source archive object (zip). |
| `memory` | `string` | `"256M"` | Available memory, e.g. 256M. |
| `timeout_seconds` | `number` | `60` | Request timeout. |
| `max_instances` | `number` | `3` | Maximum instances. |
| `ingress` | `string` | `"ALLOW_INTERNAL_ONLY"` | ALLOW_INTERNAL_ONLY (default), ALLOW_INTERNAL_AND_GCLB or ALLOW_ALL. |
| `environment` | `map(string)` | `{}` | Plain, NON-SECRET environment variables. |
| `secrets` | `map(string)` | `{}` | Secret environment variables: env var name => Secret Manager secret ID. |
| `kms_key_name` | `string` | `null` | Optional CMEK crypto key (module kms-key output key_name). |
| `project` | `string` | `null` | Project ID. Defaults to the provider project. |
| `labels` | `map(string)` | `{}` | Labels applied to every resource that supports them. |

## Outputs

| Name | Description |
|---|---|
| `name` | Function name. |
| `url` | Function URL. |
| `service_account_email` | Service account the function runs as. |

## Tests

`terraform test` in this directory runs against the local floci-gcp emulator (`make module-test-gcp`).
