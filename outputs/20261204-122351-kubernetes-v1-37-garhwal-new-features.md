# Kubernetes v1.37 "Garhwal" – new features

**Most recent release (as of 2026-12-04): Kubernetes v1.37 "Garhwal"**, announced 26 Aug 2026. The latest patch is 1.37.3 (25 Nov 2026) [2]. The official announcement says the release has 67 enhancements: 16 Stable, 23 Beta, 27 Alpha, and 1 deprecation/removal [1].

**Highlights from the official blog [1]**
- **Stable: resilient watchcache initialization.** The remaining `WatchCacheInitializationPostStartHook` gate graduates and is locked on. Watch cache (re)initialization no longer spikes requests against etcd. kube-apiserver now serves bounded requests and rejects the others with HTTP 429. Clients should honour `Retry-After` and use backoff.
- **Beta: HorizontalPodAutoscaler scale to zero.** It is now enabled by default. With `minReplicas: 0` it works for object or external metrics only, not CPU or memory. It records a `ScaledToZero` status condition.
- **Beta: manifest-based admission control configuration.** Admission webhooks and CEL policies can be loaded from files on disk via `staticManifestsDir`. They are enforced from API server startup, even when etcd is unavailable.
- **Alpha: Pod-level checkpoint and restore.** It adds the CRI RPCs `CheckpointPod` and `RestorePod`. Container runtimes must implement them.
- **Stable graduations include:**
  - KYAML, a safer YAML subset, with `kubectl get -o kyaml`.
  - The `metrics.k8s.io` v1 API, after about nine years in Beta.
  - SELinuxMount and SELinuxChangePolicy. The page I fetched was cut off at this point, so I couldn't read the details.

**Caveat:** The fetched page was truncated. I did not read the rest of the 16 Stable features, or the full Beta and Alpha lists. See the official release notes and the blog post [1] for the complete list.

## Sources

1. [Kubernetes v1.37: Garhwal](https://kubernetes.io/blog/2026/08/26/kubernetes-v1-37-release/)
2. [Kubernetes 1.37](https://kubernetes.io/releases/1.37/)
