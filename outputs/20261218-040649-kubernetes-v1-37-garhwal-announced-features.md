# Kubernetes v1.37 "Garhwal": announced features

**Summary:** The most recent release (as of 18 Dec 2026) is Kubernetes v1.37 "Garhwal", released 26 Aug 2026 [1][2][3]. It has 67 enhancements: 16 Stable, 23 Beta, 27 Alpha and 1 deprecation/removal [1].

**Highlighted features from the official announcement [1]**
- **Stable: resilient watchcache initialization.** The remaining `WatchCacheInitializationPostStartHook` gate is now locked on. Watch cache (re)initialization no longer spikes requests against etcd. kube-apiserver serves bounded requests and rejects others with HTTP 429. Clients should honor Retry-After and use backoff (KEP #4568).
- **Beta: HorizontalPodAutoscaler scale to zero.** It is now on by default. With `minReplicas: 0`, workloads using object or external metrics can scale to zero when idle. CPU and memory metrics are not supported for this (KEP #2021).
- **Beta: manifest-based admission control configuration.** Admission webhooks and CEL policies can be loaded from files on disk via `staticManifestsDir`. They are enforced from API server startup, including when etcd is unavailable (KEP #5793).
- **Alpha: Pod-level checkpoint and restore.** The CRI gains `CheckpointPod` and `RestorePod` RPCs. Container runtimes must implement them (KEP #5823).

**Features graduating to Stable (the ones I could read) [1]**
- **KYAML**, a safer subset of YAML. `kubectl get -o kyaml` is now Stable (KEP #5295).
- **The metrics.k8s.io API**, after nearly nine years in Beta. It powers HPA and `kubectl top` (KEP #5207).
- **SELinuxMount and SELinuxChangePolicy.** The post says to check workloads before upgrading from v1.36.

**Caveat:** The fetched text of the announcement was truncated, so I did not read the full list of 16 Stable features or the Beta, Alpha and deprecation details. The full release notes and changelog are on kubernetes.io and GitHub. For comparison, the previous release, v1.36 "Haru" (Apr 2026), had 70 enhancements [4].

## Sources

1. [Kubernetes v1.37: Garhwal](https://kubernetes.io/blog/2026/08/26/kubernetes-v1-37-release/)
2. [sig-release release-1.37](https://github.com/kubernetes/sig-release/tree/master/releases/release-1.37)
3. [Kubernetes Latest Version (1.37): Releases & EOL Dates](https://tecadmin.net/software/kubernetes/)
4. [Kubernetes v1.36: Haru](https://kubernetes.io/blog/2026/04/22/kubernetes-v1-36-release/)
