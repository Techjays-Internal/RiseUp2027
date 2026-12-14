# gke-workload

One Kubernetes workload and its ClusterIP Service on a GKE cluster (module `gke-cluster`).

- **Deployment** by default; **StatefulSet** with a `ReadWriteOnce` volume (`data_path`, `storage_size`) when `stateful = true` (Postgres, Redis).
- Hardened pod defaults: no privilege or privilege escalation, RuntimeDefault seccomp, no service-account token, read-only root filesystem (writable `writable_paths` as emptyDir).
- `environment` (plain), `secret_values` (a Secret `<name>-env`, injected with `secretKeyRef`), `secret_env` (existing Secrets).
- `config_files`: container path => content, mounted read-only from a ConfigMap `<name>-files`. A change rolls the pods (config-hash annotation).
- `command`, `args`, readiness probe (`health_path` HTTP, else TCP when `tcp_probe` or `stateful`), CPU/memory requests = limits.

## Provider

Objects are applied as manifests with **alekc/kubectl** (`~> 3.0`), configured from `module.<cluster>.kubernetes`:

```hcl
provider "kubectl" {
  host                   = local.kubernetes.host
  cluster_ca_certificate = local.kubernetes.cluster_ca_certificate
  token                  = local.kubernetes.token
  load_config_file       = false
}
```

`hashicorp/kubernetes` 2.38 and 3.6 were tried first: against floci-gcp's k3s both hung before sending
any request (a goroutine spinning while formatting a debug log line of a `metav1.Time`), on 2026-12-03.

## Local emulator (floci-gcp 0.14)

- GKE runs a real k3s container (`floci-gcp-gke-<project>-<cluster>`); the API server is published on
  `localhost:6550-6599` and accepts any non-empty bearer token. `gke-cluster` outputs `kubernetes` and `kubeconfig`.
- No registry: `gke-cluster` `preload_images` loads locally built images into the node's containerd
  (`docker save | ctr images import`); pods use `IfNotPresent`.
- Services are not reachable from the host: infra-pilot runs a supervised `kubectl port-forward` to the
  public Service at the URL in the root output `endpoints` (`infra-pilot open <app>` restarts it).
- nginx upstreams: mount the config at `/etc/nginx/templates/*.template`, set `NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1`
  and use `resolver ${NGINX_LOCAL_RESOLVERS}` with fully qualified `<svc>.<ns>.svc.cluster.local` hosts.

Proven end to end in `../_examples/gke-app` (pgvector StatefulSet, Redis, backend, nginx ingress).
