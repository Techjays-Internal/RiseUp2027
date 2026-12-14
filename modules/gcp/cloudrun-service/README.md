# cloudrun-service (`gcp/cloudrun-service`)

Cloud Run v2 service: dedicated service account, internal ingress by default, secrets from Secret Manager, CMEK, optional direct VPC egress.

## Region

`region` has no hard-coded default. When it is null the module uses the region configured on the `google`
provider (`data.google_client_config`), so generated roots, whose `providers.tf` always sets `region`, need no
extra input. Set `region` explicitly to place this resource in another region. Pass the same value as `kms-key` `location` when the key is used for CMEK (keys must be co-located). If neither is set,
plan fails on `coalesce` (no region).

## Usage

```hcl
module "cloudrun_service" {
  source = "../../modules/gcp/cloudrun-service"
  # ... required inputs below ...
  # region = "europe-west1" # optional; defaults to the provider region
}
```

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Service name. |
| `region` | `string` | `null` | Region. Null (default) uses the provider region. |
| `image` | `string` | required | Container image reference. |
| `args` | `list(string)` | `[]` | Optional container arguments. |
| `port` | `number` | `8080` | Container port. |
| `cpu` | `string` | `"1"` | CPU limit, e.g. "1". |
| `memory` | `string` | `"512Mi"` | Memory limit, e.g. "512Mi". |
| `min_instances` | `number` | `0` | Minimum instances (0 scales to zero). |
| `max_instances` | `number` | `3` | Maximum instances. |
| `concurrency` | `number` | `80` | Maximum concurrent requests per instance. |
| `environment` | `map(string)` | `{}` | Plain, NON-SECRET environment variables. |
| `secrets` | `map(string)` | `{}` | Secret environment variables: env var name => Secret Manager secret ID (module secretmanager-secrets output secret_ids). |
| `health_path` | `string` | `null` | HTTP liveness probe path; null disables the probe. |
| `ingress` | `string` | `"INGRESS_TRAFFIC_INTERNAL_ONLY"` | INGRESS_TRAFFIC_INTERNAL_ONLY (default), INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER or INGRESS_TRAFFIC_ALL. |
| `allow_unauthenticated` | `bool` | `false` | Grant roles/run.invoker to allUsers (public). Off by default. |
| `network` | `string` | `null` | VPC network for direct VPC egress (module vpc-network output network_id). |
| `subnet` | `string` | `null` | Subnet for direct VPC egress (module vpc-network output subnet_id); null disables VPC egress. |
| `kms_key_name` | `string` | `null` | Optional CMEK crypto key (module kms-key output key_name). |
| `deletion_protection` | `bool` | `true` | Protect the service from deletion. Set `false` explicitly for disposable dev services. |
| `project` | `string` | `null` | Project ID. Defaults to the provider project. |
| `labels` | `map(string)` | `{}` | Labels applied to every resource that supports them. |

## Outputs

| Name | Description |
|---|---|
| `uri` | Service URL. |
| `name` | Service name. |
| `service_account_email` | Service account the service runs as. |

## Tests

`terraform test` in this directory runs against the local floci-gcp emulator (`make module-test-gcp`).
