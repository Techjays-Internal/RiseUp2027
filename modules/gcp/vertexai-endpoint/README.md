# vertexai-endpoint (`gcp/vertexai-endpoint`)

Vertex AI endpoint with CMEK and optional private (VPC-peered) access. Models are deployed to it by the ML pipeline (gcloud ai endpoints deploy-model), not by Terraform.

## Region

`region` has no hard-coded default. When it is null the module uses the region configured on the `google`
provider (`data.google_client_config`), so generated roots, whose `providers.tf` always sets `region`, need no
extra input. Set `region` explicitly to place this resource in another region. Pass the same value as `kms-key` `location` when the key is used for CMEK (keys must be co-located). If neither is set,
plan fails on `coalesce` (no region).

## Usage

```hcl
module "vertexai_endpoint" {
  source = "../../modules/gcp/vertexai-endpoint"
  # ... required inputs below ...
  # region = "europe-west1" # optional; defaults to the provider region
}
```

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Endpoint display name. |
| `region` | `string` | `null` | Region. Null (default) uses the provider region. |
| `network` | `string` | `null` | Full VPC network name (projects/<number>/global/networks/<name>) for private endpoints; null for a public endpoint. |
| `kms_key_name` | `string` | `null` | Optional CMEK crypto key (module kms-key output key_name). |
| `project` | `string` | `null` | Project ID. Defaults to the provider project. |
| `labels` | `map(string)` | `{}` | Labels applied to every resource that supports them. |

## Outputs

| Name | Description |
|---|---|
| `id` | Endpoint resource ID. |
| `endpoint_name` | Numeric endpoint name. |

## Tests

`terraform test` in this directory runs against the local floci-gcp emulator (`make module-test-gcp`).
