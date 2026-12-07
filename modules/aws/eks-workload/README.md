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

## Scaling

All scaling inputs are optional; the defaults keep a fixed `replicas` count.

- **HorizontalPodAutoscaler**: `hpa_max_replicas` creates an `autoscaling/v2` HPA (min `hpa_min_replicas`, default `replicas`; CPU `hpa_cpu_target` 70 %, memory `hpa_memory_target`) and removes `replicas` from the Deployment so the HPA owns it. Needs metrics-server (`eks-cluster` `metrics_server = true`). StatefulSets are not autoscaled.
- **Disruptions**: `pdb_min_available` adds a PodDisruptionBudget for node drains and upgrades.
- **Zones**: `spread_across_zones = true` spreads pods over availability zones.

## Inputs

| Name | Type | Default | Description |
|---|---|---|---|
| `name` | `string` | required | Workload name (Deployment and Service). |
| `namespace` | `string` | `"default"` | Namespace. |
| `image` | `string` | required | Container image. |
| `args` | `list(string)` | `[]` | Optional container arguments. |
| `port` | `number` | `null` | Container and service port; null for workers without a Service. |
| `command` | `list(string)` | `[]` | Optional container command (entrypoint override). |
| `secret_values` | `map(string)` | `{}` | Secret environment variables created by this module: env name => value (stored in a Kubernetes Secret, injected with secretKeyRef). |
| `config_files` | `map(string)` | `{}` | Files to mount read-only: absolute path in the container => content (ConfigMap), e.g. an nginx config. |
| `writable_paths` | `list(string)` | `[]` | Directories backed by emptyDir, for images that write caches/pid files while the root filesystem is read-only. |
| `tcp_probe` | `bool` | `false` | Use a TCP readiness probe on the port when health_path is null (non-HTTP services). |
| `stateful` | `bool` | `false` | Run as a StatefulSet with a persistent volume (databases, caches). |
| `data_path` | `string` | `"/data"` | Mount path of the persistent volume when stateful (e.g. /var/lib/postgresql/data, /data). |
| `storage_size` | `string` | `"1Gi"` | Persistent volume size when stateful. |
| `fs_group` | `number` | `null` | Pod fsGroup so the volume is writable by the container user (e.g. 999 for postgres/redis). |
| `image_pull_policy` | `string` | `"IfNotPresent"` | IfNotPresent works for images preloaded into the emulator's k3s node. |
| `replicas` | `number` | `1` | Replicas. |
| `cpu` | `string` | `"250m"` | CPU request and limit. |
| `cpu_request` | `string` | `"50m"` | CPU reserved for scheduling (requests). Small by default so several services fit on one node; var.cpu is the limit. |
| `memory_request` | `string` | `"128Mi"` | Memory reserved for scheduling (requests). Small by default so several services fit on one node; var.memory is the limit. |
| `memory` | `string` | `"256Mi"` | Memory request and limit. |
| `environment` | `map(string)` | `{}` | Plain, NON-SECRET environment variables. |
| `secret_env` | `map(object({ secret = string, key = string }))` | `{}` | Secret environment variables: env name => { secret = Kubernetes Secret name, key = key in it }. |
| `health_path` | `string` | `null` | HTTP readiness/liveness path; null disables probes. |
| `service_type` | `string` | `"ClusterIP"` | ClusterIP (default) or LoadBalancer. |
| `read_only_root_filesystem` | `bool` | `false` | Mount the root filesystem read-only. Many off-the-shelf images need write access, so the default is false. |
| `run_as_non_root` | `bool` | `false` | Require a non-root user. Off by default because many public images run as root. |
| `wait_for_rollout` | `bool` | `true` | Wait until the Deployment is available. |
| `labels` | `map(string)` | `{}` | Labels applied to the Deployment, pods and Service. |
| `hpa_max_replicas` | `number` | `null` | Maximum replicas. Setting it creates a HorizontalPodAutoscaler (autoscaling/v2) for a Deployment and leaves the replica count to it; null (default) = fixed replicas. Needs metrics-server in the cluster (eks-cluster metrics_server = true). Ignored for StatefulSets. |
| `hpa_min_replicas` | `number` | `null` | Minimum replicas of the HorizontalPodAutoscaler (null = replicas). |
| `hpa_cpu_target` | `number` | `70` | Target average CPU utilisation in percent of cpu_request (null = no CPU metric). |
| `hpa_memory_target` | `number` | `null` | Target average memory utilisation in percent of memory_request (null = no memory metric). |
| `pdb_min_available` | `number` | `null` | Create a PodDisruptionBudget keeping at least this many pods during node drains and upgrades (null = none). |
| `spread_across_zones` | `bool` | `false` | Spread pods across availability zones (topologySpreadConstraints on topology.kubernetes.io/zone, ScheduleAnyway). |

## Outputs

| Name | Description |
|---|---|
| `service_name` | Kubernetes Service name (equals the workload name). |
| `cluster_dns` | In-cluster DNS name of the Service, e.g. for nginx upstreams. |
| `kind` | Deployment or StatefulSet. |

## Tests

`tests/scale.tftest.hcl` plans the scaling inputs offline with mock providers (`terraform test`, no emulator or credentials).
