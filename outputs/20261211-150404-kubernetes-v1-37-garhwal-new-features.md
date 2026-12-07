# Kubernetes v1.37 "Garhwal" – new features

**Summary:** As of today (2026-12-11), the most recent Kubernetes minor release I found is **v1.37 "Garhwal"**, released 26 Aug 2026. The kubernetes.io releases page lists 1.37, 1.36 and 1.35 as supported and mentions the upcoming 1.38 schedule [1]. The release has 67 enhancements: 16 Stable, 23 Beta, 27 Alpha and 1 deprecation/removal [1][3].

**Highlights from the official announcement [1]**
- **Stable:** resilient watch-cache initialization. The API server no longer spikes etcd traffic at startup. Requests that can't be served safely get HTTP 429, so clients should honor Retry-After and back off.
- **Stable:** KYAML, a safer YAML subset (`kubectl get -o kyaml`).
- **Stable:** the `metrics.k8s.io` v1 API, after nearly nine years in Beta.
- **Stable:** SELinuxMount and SELinuxChangePolicy.
- **Beta:** HorizontalPodAutoscaler scale-to-zero (`minReplicas: 0`), now on by default. It works with object or external metrics only.
- **Beta:** manifest-based admission control configuration. Webhooks and CEL policies load from files on disk via `staticManifestsDir`.
- **Alpha:** Pod-level checkpoint and restore, via new CRI RPCs `CheckpointPod` and `RestorePod`.

**Other notable items from independent write-ups [2][3]**
- Gang scheduling: the Workload and PodGroup APIs reach `scheduling.k8s.io/v1beta1`, with workload-aware preemption [3].
- Stable in-tree Storage Version Migrator, and Stable node-declared features [3].
- Beta etcd RangeStream, and Beta compressed WatchList responses [3].
- Stable DRA device status [3].
- Per-container `ulimits` in the security context (a proposal listed in the pre-release tracker; I didn't confirm its stage in the final release) [2].
- A Recreate update strategy for StatefulSets (Alpha) and `maxUnavailable` for StatefulSets (Beta) [2].
- A standard NUMA-node device attribute for DRA (Alpha) [2].

**Caveats:** The Cloudsmith piece [2] was written before release and lists 86 tracked enhancements, against the final 67 in the official post [1]. Treat its items as plans, not confirmed contents. The fetched pages were truncated, so this isn't the full list of 16 Stable features. See the official release notes for the complete list.

## Sources

1. [Kubernetes v1.37: Garhwal (official blog)](https://kubernetes.io/blog/2026/08/26/kubernetes-v1-37-release/)
2. [Kubernetes 1.37 – What you need to know (Cloudsmith)](https://cloudsmith.com/blog/kubernetes-1-37-what-you-need-to-know)
3. [Kubernetes 1.37 (Garhwal) – ape factory](https://www.apefactory.com/en/insights/kubernetes-1.37-garhwal-release/)
