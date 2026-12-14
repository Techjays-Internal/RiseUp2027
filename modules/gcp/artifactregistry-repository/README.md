# artifactregistry-repository (`gcp/artifactregistry-repository`)

Docker repository with immutable tags, CMEK and a cleanup policy.

## Region

`region` has no hard-coded default. When it is null the module uses the region configured on the `google`
provider (`data.google_client_config`), so generated roots, whose `providers.tf` always sets `region`, need no
extra input. Set `region` explicitly to place this resource in another region. Pass the same value as `kms-key` `location` when the key is used for CMEK (keys must be co-located). If neither is set,
plan fails on `coalesce` (no region).

## Usage

```hcl
module "artifactregistry_repository" {
  source = "../../modules/gcp/artifactregistry-repository"
  # ... required inputs below ...
  # region = "europe-west1" # optional; defaults to the provider region
}
```

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Repository ID. |
| `region` | `string` | `null` | Repository location (region). Null (default) uses the provider region. |
| `keep_versions` | `number` | `20` | Most recent versions kept by the cleanup policy. |
| `kms_key_name` | `string` | `null` | Optional CMEK crypto key (module kms-key output key_name). |
| `project` | `string` | `null` | Project ID. Defaults to the provider project. |
| `labels` | `map(string)` | `{}` | Labels applied to every resource that supports them. |

## Outputs

| Name | Description |
|---|---|
| `id` | Repository ID. |
| `registry` | Docker registry host/path for image references. |

## Tests

`terraform test` in this directory runs against the local floci-gcp emulator (`make module-test-gcp`).
