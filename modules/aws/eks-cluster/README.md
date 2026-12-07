# EKS cluster (`aws/eks-cluster`)

EKS control plane with a managed node group, control-plane logging and envelope encryption of Kubernetes Secrets.

## Usage

```hcl
module "cluster" {
  source             = "../../modules/aws/eks-cluster"
  name               = "shop"
  subnet_ids         = module.network.subnet_ids
  security_group_ids = [module.network.security_group_id]
  kms_key_arn        = module.kms.key_arn
}
```

## Security defaults

- Kubernetes Secrets encrypted with the customer-managed key.
- All five control-plane log types enabled, in a log group with retention and the customer-managed key.
- Private API endpoint; a public endpoint must be enabled explicitly and limited to `public_access_cidrs`.
- Cluster and node roles use only the AWS-managed EKS policies.
- `kubeconfig` output authenticates with `aws eks get-token` (no static credentials).

## Local emulator (Floci)

**Runs for real**: the emulator starts a k3s container per cluster and returns a host-reachable endpoint (`https://localhost:<port>`) with a CA in the certificate. Authentication uses `aws eks get-token`; the emulator rejects its shared `test/test` key for cluster-admin, so callers need a real IAM access key (see `_examples/compute-eks`). Verified end to end in `_examples/compute-eks`.

## Scanner notes

Checkov and Trivy: no findings.

## Scaling

- **Nodes**: `node_min_size` / `node_desired_size` / `node_max_size` bound the managed node group; `node_capacity_type = "SPOT"` for interruptible capacity.
- **Cluster Autoscaler readiness**: `cluster_autoscaler = true` creates its IAM role through EKS Pod Identity (service account `kube-system/cluster-autoscaler`, output `cluster_autoscaler_role_arn`). Managed node groups already carry the auto-discovery tags. Install the autoscaler itself (Helm chart) separately, and set `node_desired_size = node_min_size` because Terraform resets the desired size on every apply.
- **Pod autoscaling**: `metrics_server = true` installs the metrics-server add-on that HorizontalPodAutoscalers (`eks-workload` `hpa_max_replicas`) need.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Cluster name. |
| `kubernetes_version` | `string` | `"1.34"` | Kubernetes version of the control plane. |
| `subnet_ids` | `list(string)` | required | Private subnets for the control-plane ENIs and nodes (module vpc-network output subnet_ids). |
| `security_group_ids` | `list(string)` | `[]` | Extra security groups for the control-plane ENIs (module vpc-network output security_group_id). |
| `public_endpoint` | `bool` | `false` | Expose the Kubernetes API publicly (restricted to public_access_cidrs). Private only by default. |
| `public_access_cidrs` | `list(string)` | `[]` | CIDRs allowed to reach the public API endpoint when public_endpoint is true. |
| `kms_key_arn` | `string` | required | Customer-managed KMS key for Kubernetes Secrets encryption and control-plane logs (module kms-key output key_arn). |
| `log_retention_days` | `number` | `365` | Retention of control-plane logs. |
| `node_group_enabled` | `bool` | `true` | Create a managed node group. |
| `node_instance_types` | `list(string)` | `["t4g.medium"] # Graviton: images built on Apple Silicon are arm64` | Instance types for the managed node group. |
| `node_desired_size` | `number` | `1` | Desired number of nodes. |
| `node_min_size` | `number` | `1` | Minimum number of nodes. |
| `node_max_size` | `number` | `3` | Maximum number of nodes. |
| `tags` | `map(string)` | `{}` | Tags applied to every resource. |
| `admin_role_arn` | `string` | `null` | IAM role granted cluster admin through an EKS access entry (infra-pilot: local.k8s_admin_role_arn). |
| `kubeconfig_env` | `map(string)` | `{}` | Environment for `aws eks get-token` in the kubeconfig output (infra-pilot: local.k8s_exec_env; empty on real AWS). |
| `node_ami_type` | `string` | `"AL2023_ARM_64_STANDARD"` | Node AMI type; must match the instance architecture (AL2023_ARM_64_STANDARD for Graviton, AL2023_x86_64_STANDARD for x86). |
| `ebs_csi_driver` | `bool` | `true` | Install the EBS CSI driver add-on (persistent volumes for StatefulSets). Not available on the emulator. |
| `cluster_autoscaler` | `bool` | `false` | Create the IAM role (EKS Pod Identity, service account kube-system/cluster-autoscaler) that the Kubernetes Cluster Autoscaler needs to resize the managed node group between node_min_size and node_max_size. The autoscaler itself is installed separately. Set node_desired_size = node_min_size: Terraform resets the desired size on every apply. |
| `metrics_server` | `bool` | `false` | Install the metrics-server EKS add-on (CPU/memory metrics for HorizontalPodAutoscalers, eks-workload hpa_max_replicas). |
| `node_capacity_type` | `string` | `null` | ON_DEMAND or SPOT for the managed node group (null = provider default, ON_DEMAND). |

## Outputs

| Name | Description |
|---|---|
| `cluster_name` | Cluster name. |
| `endpoint` | Kubernetes API server endpoint. |
| `certificate_authority` | Base64-encoded cluster CA certificate. |
| `node_role_arn` | IAM role of the worker nodes. |
| `kubeconfig` | Kubeconfig for the cluster. Authenticates with `aws eks get-token` (as admin_role_arn when set). |
| `kubernetes` | Connection settings for the kubectl provider: map to local.kubernetes in the root module (the token is issued in providers.tf). |
| `cluster_autoscaler_role_arn` | IAM role of the Cluster Autoscaler (service account kube-system/cluster-autoscaler); null unless cluster_autoscaler = true. |

## Tests

Tested through `modules/aws/_examples/compute-eks` (`terraform test` there). It runs against the local emulator (`AWS_ENDPOINT_URL=http://localhost:4566`), applies the module, checks its outputs and destroys everything.

`tests/scale.tftest.hcl` plans the scaling inputs offline with mock providers (no emulator or credentials).
