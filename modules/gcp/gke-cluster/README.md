# gke-cluster (`gcp/gke-cluster`)

Private, VPC-native GKE cluster: private nodes, Workload Identity, shielded nodes, Dataplane V2 network policy, CMEK for Kubernetes secrets, release channel, managed node pool, Binary Authorization (project policy) and intranode visibility. Every cluster carries the label `managed-by = infra-pilot` in addition to `labels`.

## Region

`location` has no hard-coded default. When it is null the module uses the region configured on the `google`
provider (`data.google_client_config`), so generated roots, whose `providers.tf` always sets `region`, need no
extra input. Set `location` explicitly to place this resource in another region. Set a zone (e.g. `europe-west1-b`) for a zonal cluster. If neither is set,
plan fails on `coalesce` (no region).

## Usage

```hcl
module "gke_cluster" {
  source = "../../modules/gcp/gke-cluster"
  # ... required inputs below ...
  # location = "europe-west1" # optional; defaults to the provider region
}
```

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Cluster name. |
| `location` | `string` | `null` | Region (regional cluster) or zone (zonal cluster). Null (default) uses the provider region (regional cluster). |
| `network` | `string` | required | VPC network (module vpc-network output network_name). |
| `subnet` | `string` | required | Subnet (module vpc-network output subnet_name). |
| `release_channel` | `string` | `"REGULAR"` | RAPID, REGULAR or STABLE. |
| `private_endpoint` | `bool` | `false` | Make the control plane reachable only from inside the VPC (production). |
| `master_cidr` | `string` | `"172.16.0.0/28"` | /28 range for the control plane. |
| `authorized_networks` | `list(string)` | `[]` | CIDR ranges allowed to reach the control plane. |
| `node_count` | `number` | `1` | Nodes in the managed node pool (per zone for regional clusters). |
| `machine_type` | `string` | `"e2-standard-2"` | Node machine type. |
| `kms_key_name` | `string` | `null` | Optional CMEK crypto key for Kubernetes secrets and node boot disks (module kms-key output key_name). |
| `deletion_protection` | `bool` | `true` | Protect the cluster from deletion. Set `false` explicitly for disposable dev clusters. |
| `project` | `string` | `null` | Project ID. Defaults to the provider project. |
| `labels` | `map(string)` | `{}` | Labels applied to every resource that supports them. |
| `preload_images` | `list(string)` | `[]` | Emulator only: locally built image references to load into the k3s node (the GCP emulator has no registry). Leave empty on real GKE. |
| `binary_authorization` | `string` | `"PROJECT_SINGLETON_POLICY_ENFORCE"` | Binary Authorization evaluation mode. The project's default policy allows all images until restricted; needs the Binary Authorization API (set `DISABLED` where it is not enabled). |
| `intranode_visibility` | `bool` | `true` | Route same-node pod-to-pod traffic through the VPC so flow logs and firewall rules see it. |

## Outputs

| Name | Description |
|---|---|
| `cluster_name` | Cluster name. |
| `endpoint` | Control-plane endpoint (host or host:port). |
| `ca_certificate` | Base64-encoded cluster CA certificate. |
| `location` | Cluster location. |
| `kubernetes` | Connection settings for the kubernetes provider: map to local.kubernetes in the root module. |
| `kubeconfig` | kubeconfig for kubectl and infra-pilot health checks (bearer token from the Google credentials). |

## Tests

`terraform test` in this directory runs against the local floci-gcp emulator (`make module-test-gcp`).
