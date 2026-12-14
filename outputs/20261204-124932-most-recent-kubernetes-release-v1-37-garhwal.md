# Most recent Kubernetes release: v1.37 "Garhwal"

**Summary:** As of 2026-12-04, the newest minor release I found is **Kubernetes v1.37 "Garhwal"**, released 26 Aug 2026. It has 67 enhancements: 16 Stable, 23 Beta, 27 Alpha and 1 deprecation/removal [1][2][3]. I read only the truncated first part of each page, so this is not the complete list. I did not look for later patch releases.

**Key features**
- **Stable**
  - **Resilient watch cache initialization.** API server startup and recovery no longer spike requests against etcd. Excess requests get HTTP 429, so clients should honour `Retry-After` and back off [1][3].
  - **KYAML.** `kubectl get -o kyaml` is now Stable [1][3].
  - **`metrics.k8s.io/v1` API.** It moves to Stable after years in Beta, with the same resource types and fields as v1beta1 [1][3].
  - **Pod Certificates and ClusterTrustBundles.** These give workloads X.509 identity as an alternative to service account JWTs. Core Kubernetes has no built-in signer yet, so you need a third-party or custom one [3].
  - **In-place resize for init and sidecar containers.** Per PerfectScale, this part is GA [2].
  - **Configurable HPA tolerance.** You can set it per HPA and per scaling direction [2].
  - **Node declared features.** Nodes publish `status.declaredFeatures`, and the scheduler uses it for placement [2].
  - **SELinuxMount and SELinuxChangePolicy.** These are listed as Stable in the official post [1], and PerfectScale warns that SELinux mount labeling changes can break existing workloads on SELinux-enabled clusters [2].
- **Beta**
  - **HPA scale to zero.** It is on by default. Set `minReplicas: 0` for workloads that use object or external metrics. CPU and memory metrics are not supported [1][2][3].
  - **Manifest-based admission control configuration.** Webhooks and CEL policies can load from files on disk [1].
  - **Memory QoS.** It uses cgroup v2 memory controls [2].
  - **Pod-level resource managers.** [2]
  - **Rootless kubelet.** [2]
  - **Native gang scheduling.** This uses the Workload and PodGroup APIs, now with workload-aware preemption and PodGroup queueing [2][3].
  - **DRA ResourceClaim support for workloads.** [3]
  - **etcd RangeStream.** Large lists are returned in chunks to reduce memory spikes [3].
- **Alpha**
  - **Pod-level checkpoint and restore.** This adds CRI RPCs, which runtimes must implement [1][2].
  - **Cooperative Eviction Request API.** [2]
- **Deprecation:** kube-dns is being deprecated [3].

**Caveat:** Third-party summaries differ slightly in emphasis. The official post [1] is authoritative. I did not verify the full Stable list or the complete release notes.

## Sources

1. [Kubernetes v1.37: Garhwal (official blog)](https://kubernetes.io/blog/2026/08/26/kubernetes-v1-37-release/)
2. [Kubernetes v1.37 (Garhwal): What's New and Improved – PerfectScale](https://www.perfectscale.io/blog/kubernetes-v1-37-whats-new)
3. [Kubernetes 1.37 Adds Workload Identity, Scale-to-Zero, and New Support for AI Workloads – ADTmag](https://adtmag.com/articles/2026/08/31/kubernetes-1dot37.aspx)
