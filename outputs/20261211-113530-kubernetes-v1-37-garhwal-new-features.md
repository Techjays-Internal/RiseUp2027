# Kubernetes v1.37 "Garhwal": new features

**Summary.** The most recent release I found is Kubernetes v1.37 "Garhwal", released 26 Aug 2026. It has 67 enhancements: 16 Stable, 23 Beta, 27 Alpha and 1 deprecation/removal [1][2]. I didn't find a v1.38 release. The pages were truncated, so this is not the full feature list. See the official release notes for that.

**Highlights**
- **Pod Certificates and ClusterTrustBundles reach Stable.** Kubelet can obtain and rotate X.509 certificates for workloads as an alternative to service-account JWTs. Core Kubernetes ships no signer yet, so you must deploy your own or a third-party one [2][3]. The v1 API drops the `PKIXPublicKey` and `ProofOfPossession` fields from PodCertificateRequest [3].
- **`metrics.k8s.io/v1` reaches Stable** after about nine years in Beta, with the same schema as v1beta1 [1][2][3].
- **KYAML reaches Stable.** `kubectl get -o kyaml` is now Stable [1][2].
- **Resilient watch cache initialization reaches Stable.** This avoids request spikes against etcd at API server startup. Clients should handle HTTP 429 with Retry-After and backoff [1][2].
- **SELinuxMount reaches Stable.** One independent source calls it the only change likely to break an upgrade [3].
- **HPA scale-to-zero is Beta and on by default.** Set `minReplicas: 0`. It works with object or external metrics only, not CPU or memory [1][2].
- **Manifest-based admission control is Beta.** Policies are loaded from files on disk via `staticManifestsDir`, so they are enforced at startup even if etcd is down [1][3].
- **Gang scheduling is Beta.** It adds workload-aware preemption and PodGroup queueing. DRA ResourceClaim support for workloads is also Beta [2].
- **etcd RangeStream is Beta.** It streams large list results to reduce memory spikes [2]. One blog says it needs etcd 3.7+ and falls back to plain Range on older versions [3].
- **Pod-level checkpoint and restore is Alpha.** It adds `CheckpointPod` and `RestorePod` CRI RPCs, and the container runtime must implement them [1].
- **Deprecations.** kube-dns is deprecated [2]. One blog also mentions a deprecated kube-proxy mode [3]. I did not verify which mode.

**Caveat.** Performance figures such as "40–55% off cache warm-up on 5000 nodes" come from a single third-party blog [3]. I did not verify them against official sources.

## Sources

1. [Kubernetes v1.37: Garhwal (official blog)](https://kubernetes.io/blog/2026/08/26/kubernetes-v1-37-release/)
2. [Kubernetes 1.37 Adds Workload Identity, Scale-to-Zero, and New Support for AI Workloads (ADTmag)](https://adtmag.com/articles/2026/08/31/kubernetes-1dot37.aspx)
3. [Kubernetes 1.37 'Garhwal': what's worth adopting (hogin.pro)](https://hogin.pro/posts/kubernetes-1-37-garhwal-production-features/)
