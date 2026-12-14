# vpc-network (`gcp/vpc-network`)

Custom-mode VPC with one private subnet, flow logs, deny-all ingress and internal-only allow.

## Region

`region` has no hard-coded default. When it is null the module uses the region configured on the `google`
provider (`data.google_client_config`), so generated roots, whose `providers.tf` always sets `region`, need no
extra input. Set `region` explicitly to place this resource in another region. Pass the same value as `kms-key` `location` when the key is used for CMEK (keys must be co-located). If neither is set,
plan fails on `coalesce` (no region).

## Usage

```hcl
module "vpc_network" {
  source = "../../modules/gcp/vpc-network"
  # ... required inputs below ...
  # region = "europe-west1" # optional; defaults to the provider region
}
```

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Network name (usually the application name). |
| `region` | `string` | `null` | Region of the private subnet. Null (default) uses the provider region. |
| `cidr` | `string` | `"10.60.0.0/20"` | Primary range of the private subnet. |
| `private_service_access` | `bool` | `true` | Reserve a range and peer with Service Networking (Cloud SQL private IP). Not supported by the local emulator. |
| `project` | `string` | `null` | Project ID. Defaults to the provider project. |
| `labels` | `map(string)` | `{}` | Labels applied to every resource that supports them. |

## Outputs

| Name | Description |
|---|---|
| `network_id` | Network ID. |
| `network_name` | Network name. |
| `network_self_link` | Network self link (for Cloud SQL private_network). |
| `subnet_id` | Private subnet ID. |
| `subnet_name` | Private subnet name. |
| `private_service_access` | Whether private services access (Service Networking peering) is configured. |

## Tests

`terraform test` in this directory runs against the local floci-gcp emulator (`make module-test-gcp`).
