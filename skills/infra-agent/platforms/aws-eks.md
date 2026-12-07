# Platform: Kubernetes on EKS

## Use this when (evidence)
- The team already runs Kubernetes: Helm charts, Kustomize, manifests (`k8s/`, `deploy/`,
  `charts/`), operators or CRDs the app depends on, or a written requirement for Kubernetes.
- Do not choose EKS for a small app that only has a Dockerfile: the control plane alone costs
  more than an ECS service. Say why ECS is not enough.

## Modules
| Need | Module |
|---|---|
| Network | `vpc-network` |
| Cluster and managed node group | `eks-cluster` (`kubernetes_version`, `node_instance_types`, `node_min_size`/`node_desired_size`/`node_max_size`, `public_endpoint`, `public_access_cidrs`, `kms_key_arn`, `ebs_csi_driver`) |
| Each service | `eks-workload` |
| Persistent volumes | `eks-ebs-storage` (real AWS), `eks-local-storage` (emulator) |

The generated `providers.tf` adds the Kubernetes access locals and `aws_eks_cluster_auth`
(`internal/target/aws.go`). On a real account the API allow-list is this machine's current IP as
a /32, resolved at plan time and never committed.

## dev vs staging
| Setting | dev | staging | Note |
|---|---|---|---|
| Nodes | 1-2 small nodes | at least 2 nodes in 2 AZs | zone redundancy |
| Workload replicas | 1 | at least 2 | raised in the spec (`ApplyProfile`); the ENV gate checks ECS services, so on EKS check the replica count in the review by hand |
| NAT | one | one per AZ | ENV-005 |
| API endpoint | public, operator /32 | private, or operator /32 | never `0.0.0.0/0` |
| Logs | module default | at least 365 days | ENV-006 |

## Health check
Service endpoints, and pod readiness through the read-only checks. Port-forward checks use one
unprivileged local port per public service (`GuardFiles`: no port below 1024, no duplicates;
lesson P37 in `docs/plan-reviews/example-voting-app-2026-12-04.md`).

## Teardown caveats
LoadBalancer Services and volume claims create AWS resources outside Terraform (load balancers,
EBS volumes): delete the workloads before the cluster and check for leftovers. Node groups take
several minutes to delete.
