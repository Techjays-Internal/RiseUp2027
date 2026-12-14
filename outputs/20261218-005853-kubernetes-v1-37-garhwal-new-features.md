# Kubernetes v1.37 "Garhwal" – new features

**Summary:** As of 18 Dec 2026, the most recent minor release is **Kubernetes v1.37 "Garhwal"**, released 26 Aug 2026 [1][2][3]. The latest patch is 1.37.4, from 8 Dec 2026 [3]. It has 67 enhancements: 16 Stable, 23 Beta, 27 Alpha and 1 deprecation/removal [1].

**Highlights from the official announcement [1]:**
- **Stable: resilient watch cache initialization.** The `WatchCacheInitializationPostStartHook` gate is now Stable and locked on. API server startup and recovery no longer spike requests against etcd. kube-apiserver now rejects excess expensive list/watch requests with HTTP 429. Custom controllers and operators should therefore honor `Retry-After` and use backoff (KEP #4568).
- **Beta: HorizontalPodAutoscaler scale to zero.** It is now enabled by default. For workloads using object or external metrics, you can set `minReplicas: 0`. The HPA records a `ScaledToZero` condition while a workload is held at zero. It doesn't work with CPU or memory metrics (KEP #2021).
- **Beta: manifest-based admission control configuration.** Admission webhooks and CEL policies can load from files on disk via `staticManifestsDir`. They are enforced from API server startup, keep working while etcd is unavailable, and can protect the API-based admission resources (KEP #5793).
- **Alpha: Pod-level checkpoint and restore.** This adds `CheckpointPod` and `RestorePod` RPCs to the CRI. Container runtimes must implement them as well (KEP #5823).

**Other features graduating to Stable [1]:**
- **KYAML:** a safer subset of YAML. `kubectl get -o kyaml` is now Stable (KEP #5295).
- **`metrics.k8s.io` API:** it is Stable after nearly nine years in Beta (KEP #5207).
- **SELinuxMount and SELinuxChangePolicy:** the release page says to check v1.36 clusters for affected workloads before upgrading. The changelog snippet I saw says the same.

**Caveats:** The announcement page was truncated when I fetched it. The remaining Stable features (of 16), the other Beta and Alpha items, and the deprecations are not covered here. See the full release notes and the kubernetes.io post for the complete list. The previous release, v1.36 "Haru" (22 Apr 2026), is not the latest.

## Sources

1. [Kubernetes v1.37: Garhwal](https://kubernetes.io/blog/2026/08/26/kubernetes-v1-37-release/)
2. [sig-release: Kubernetes v1.37 release information](https://github.com/kubernetes/sig-release/tree/master/releases/release-1.37)
3. [Kubernetes Latest Version (1.37): Releases & EOL Dates (TecAdmin)](https://tecadmin.net/software/kubernetes/)
