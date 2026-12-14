# Kubernetes v1.37 "Garhwal" – new features

**Summary:** As of 2026-12-18 the most recent minor release I found is **Kubernetes v1.37 "Garhwal"**, released 26 Aug 2026 [1][3]. It has 67 enhancements: 16 Stable, 23 Beta, 27 Alpha and 1 deprecation/removal [1]. (v1.36 "Haru", from 22 Apr 2026, is the previous release. The kubernetes.io v1.36 page still lists patch releases, which is normal for a supported version.) I did not find a newer minor release.

**Highlights from the official release blog [1]:**
- **Stable – resilient watch cache initialization:** The remaining `WatchCacheInitializationPostStartHook` gate graduates. Watch cache (re)initialization no longer causes etcd traffic spikes. kube-apiserver now rejects excess requests with HTTP 429, so clients and controllers should honor Retry-After and back off.
- **Beta – HorizontalPodAutoscaler scale to zero:** It is now enabled by default. It works with object or external metrics, and you set `minReplicas: 0`. A `ScaledToZero` status condition is recorded. It does not work for CPU or memory metrics.
- **Beta – manifest-based admission control configuration:** Admission webhooks and CEL policies can load from files on disk through `staticManifestsDir`. They are enforced from API server startup, including when etcd is unavailable.
- **Alpha – pod-level checkpoint and restore:** New CRI `CheckpointPod` and `RestorePod` RPCs. The container runtime must implement them too.
- **Stable graduations include:**
  - KYAML, with `kubectl get -o kyaml`.
  - The `metrics.k8s.io` v1 API, after about nine years in beta.
  - SELinuxMount and SELinuxChangePolicy.

  The blog's full Stable list was truncated in my fetch, so I haven't seen all 16.

**Independent confirmation (Oracle OKE announcement) [2]:** It also lists HPA scale to zero (Beta) and resilient watch cache initialization (Stable). It adds Pod certificates and ClusterTrustBundles (Stable), and Dynamic Resource Allocation enhancements (Stable). The DRA items include extended-resource compatibility, device taints and tolerations, NUMA topology data and richer device status. These two items come from a vendor summary. I did not see them in the part of the official blog I read.

**Caveats:** The official blog was truncated, so this isn't the complete feature list. For that, see the full release notes and changelog. One third-party site (versionlog.com) described v1.36 in ways that conflict with the official blog, so I did not use it.

## Sources

1. [Kubernetes v1.37: Garhwal (official release blog)](https://kubernetes.io/blog/2026/08/26/kubernetes-v1-37-release/)
2. [Kubernetes v1.37 is now available on OCI Kubernetes Engine (OKE)](https://blogs.oracle.com/cloud-infrastructure/kubernetes-v1-37-is-now-available-on-oke)
3. [kubernetes/sig-release: release-1.37](https://github.com/kubernetes/sig-release/tree/master/releases/release-1.37)
