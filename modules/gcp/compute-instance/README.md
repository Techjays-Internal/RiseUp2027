# compute-instance (`gcp/compute-instance`)

Shielded VM on Container-Optimized OS running one container (gce-container-declaration), OS Login only, no external IP by default, dedicated service account, CMEK boot disk.

## Zone

`zone` has no hard-coded default. Resolution order: `var.zone`, then the zone set on the `google` provider,
then the first zone that is `UP` in the provider region (`data.google_compute_zones`, sorted). Set `zone`
explicitly for a deterministic placement; the module test does (`us-central1-a`).

## Usage

```hcl
module "web" {
  source       = "../../modules/gcp/compute-instance"
  name         = "web"
  image        = "nginx:1.29-alpine"
  subnet       = module.network.subnet_id
  kms_key_name = module.kms.key_name
  # zone       = "europe-west1-b" # optional
}
```

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Instance name. |
| `zone` | `string` | `null` | Zone. Null (default) uses the provider zone, else the first available zone of the provider region. |
| `machine_type` | `string` | `"e2-small"` | Machine type. |
| `image` | `string` | required | Container image the VM runs. |
| `environment` | `map(string)` | `{}` | Plain, NON-SECRET environment variables for the container. |
| `boot_image` | `string` | `"cos-cloud/cos-stable"` | Boot image (Container-Optimized OS). |
| `disk_size_gb` | `number` | `20` | Boot disk size in GB. |
| `subnet` | `string` | required | Subnet (module vpc-network output subnet_id). |
| `external_ip` | `bool` | `false` | Attach an ephemeral external IP. Off by default. |
| `network_tags` | `list(string)` | `[]` | Network tags for firewall targeting. |
| `kms_key_name` | `string` | `null` | Optional CMEK crypto key for the boot disk (module kms-key output key_name). |
| `project` | `string` | `null` | Project ID. Defaults to the provider project. |
| `labels` | `map(string)` | `{}` | Labels applied to every resource that supports them. |

## Outputs

| Name | Description |
|---|---|
| `name` | Instance name. |
| `internal_ip` | Internal IP address. |
| `service_account_email` | Service account the VM runs as. |

## Tests

`terraform test` in this directory runs against the local floci-gcp emulator (`make module-test-gcp`).
