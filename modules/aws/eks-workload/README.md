# eks-workload

One Kubernetes workload and its Service on an EKS cluster (module `eks-cluster`). Same inputs and
behaviour as `gcp/gke-workload` (the manifests are cloud-neutral).

- **Deployment** by default; **StatefulSet** with a `ReadWriteOnce` volume (`data_path`, `storage_size`) when `stateful = true` (Postgres, Redis).
- Hardened pod defaults: no privilege or privilege escalation, RuntimeDefault seccomp, no service-account token automount.
- `environment` (plain), `secret_values` (a Secret `<name>-env`, injected with `secretKeyRef`), `secret_env` (existing Secrets).
- `config_files`: container path => content, mounted read-only from a ConfigMap `<name>-files`. A change rolls the pods.
- `command`, `args`, readiness probe (`health_path` HTTP, else TCP when `tcp_probe` or `stateful`), CPU/memory requests = limits.
- Images: ECR references (`<account>.dkr.ecr.<region>.amazonaws.com/<repo>:<tag>`). On Floci the EKS
  node mirrors that host name to the emulator's registry, so locally built images need no preloading.

## Provider

Applied with **alekc/kubectl** (`~> 3.0`). infra-pilot generates the provider in `providers.tf`
from `local.kubernetes = module.cluster.kubernetes`, with a token issued for the cluster-admin role
(see `eks-cluster` `admin_role_arn`). `hashicorp/kubernetes` is not used: it hung against k3s (see `gcp/gke-workload`).
