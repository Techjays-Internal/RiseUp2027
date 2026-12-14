# New features in the most recent Kubernetes release (v1.38, "The Lotus of the Heart")

**Summary:** The most recent Kubernetes release as of 2026-12-18 is **v1.38** ("The Lotus of the Heart"), released December 16, 2026 [1]. The official release blog counts 69 enhancements: 12 graduated to Stable, 28 to Beta, and 29 entering Alpha [1][3]. The headline additions are below.

**Stable (generally available)**
- **Pod-level resources and in-place Pod-level resize:** A Pod can set a shared CPU, memory and hugepages budget via `spec.resources`, and adjust its aggregate CPU/memory requests and limits without recreating the Pod. Both are enabled by default on Linux nodes. Users of LimitedSwap should read the swap change before upgrading [1][3].
- **DRA partitionable devices:** Drivers can advertise partitions of a physical device (e.g., NVIDIA MIG GPUs), and the scheduler prevents conflicting partitions from being allocated at once [1][2][3]. Consumable capacity (independent claims drawing shares of one device) and device binding conditions (wait for device readiness before binding) also went Stable [2][3].
- **WebSocket streaming in kubectl:** `exec`, `attach`, `cp` and `port-forward` now use WebSockets with SPDY fallback; the related gates are locked on [1][2].
- **Streaming list for informers (WatchList):** Informers receive list data as a watch stream from the API server's watch cache instead of paging from etcd. In a 5,000-node test, P99 streamed pod-list latency fell from 60 s to about 30 s [1].
- **kuberc** is also Stable, per the release blog [1].

**Beta**
- **Workload-aware scheduling:** Topology-aware scheduling, the CompositePodGroup API, reusable scheduling APIs for workload controllers, and Job integration (`spec.scheduling`) reached Beta. It remains opt-in [1][3].

**Alpha**
- **Dynamic Pods (`pods/dynamic` subresource):** Regular containers can be added to or removed from eligible running Linux Pods (DynamicContainers gate), and this extends to node-local ephemeral volumes. Aimed at AI agents running short-lived tasks [1][2][3].
- **Network-isolated pod sandboxes (KEP-6313):** Pods can opt out of the default cluster network, with only a loopback interface initially and no normal Service endpoint discovery [2].
- **Opt-in userspace TCP proxy (KEP-6032):** Adds localhost NodePort access for nftables-based kube-proxy, which is moving toward becoming the default backend; the IPVS backend is being retired [2].

**Upgrade notes:** Stricter IP/CIDR validation can reject previously accepted values, obsolete feature gates must be removed, and on cgroup v2 LimitedSwap nodes a Pod whose pod-level memory request equals its limit gets no swap [3].

**Caveats:** The release blog's full feature list was only partly readable in my fetch, so this list is not exhaustive; the official release notes are the complete reference. The in-place resize covers CPU and memory only, not GPUs [3]. Sources agree on the headline counts and features. I did not find conflicting claims, though I did not verify every secondary article's detail.

## Sources

1. [Kubernetes v1.38: The Lotus of the Heart (official Kubernetes blog)](https://kubernetes.io/blog/2026/12/16/kubernetes-v1-38-release/)
2. [Kubernetes 1.38 advances resource optimization and cluster networking (Network World)](https://www.networkworld.com/article/4262598/kubernetes-1-38-advances-resource-optimization-and-cluster-networking.html)
3. [Kubernetes 1.38 Stabilizes GPU Sharing and Pod Resource Resizing (Virtualization Review)](https://virtualizationreview.com/articles/2026/12/17/kubernetes-1-38-stabilizes-gpu-sharing-and-pod-resource-resizing.aspx)
