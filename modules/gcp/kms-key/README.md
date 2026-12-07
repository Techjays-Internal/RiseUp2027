# kms-key (`gcp/kms-key`)

Key ring and a symmetric crypto key with automatic rotation, used for CMEK by the other modules.

## Region

`location` has no hard-coded default. When it is null the module uses the region configured on the `google`
provider (`data.google_client_config`), so generated roots, whose `providers.tf` always sets `region`, need no
extra input. Set `location` explicitly to place this resource in another region. Use the region of the resources this key encrypts. If neither is set,
plan fails on `coalesce` (no region).

## Usage

```hcl
module "kms_key" {
  source = "../../modules/gcp/kms-key"
  # ... required inputs below ...
  # location = "europe-west1" # optional; defaults to the provider region
}
```

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Key ring name (usually the application name). The crypto key is named <name>-key. |
| `location` | `string` | `null` | Key ring location. Use the region of the resources it encrypts (CMEK keys must be co-located). Null (default) uses the provider region. |
| `rotation_period` | `string` | `"7776000s"` | Automatic rotation period (seconds with an s suffix). Default 90 days. |
| `protection_level` | `string` | `"SOFTWARE"` | SOFTWARE or HSM. |
| `encrypter_members` | `list(string)` | `[]` | IAM members (e.g. service agents) granted encrypt/decrypt on the key. |
| `project` | `string` | `null` | Project ID. Defaults to the provider project. |
| `labels` | `map(string)` | `{}` | Labels applied to every resource that supports them. |

## Outputs

| Name | Description |
|---|---|
| `key_ring_id` | Key ring ID. |
| `key_name` | Crypto key resource name; pass to kms_key_name of the other modules. |

## Tests

`terraform test` in this directory runs against the local floci-gcp emulator (`make module-test-gcp`).
