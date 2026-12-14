# Kubernetes v1.36 "Haru": new features

**Summary.** The most recent Kubernetes minor release I could find is **v1.36 "ハル (Haru)"**, released 22 April 2026. The official releases page lists it as actively supported, with patch 1.36.8 on 2026-12-08 [1][2]. I found no v1.37 announcement, but my search for one returned nothing, so I can't rule out that a newer release exists.

**Size.** The release has 70 enhancements: 18 Stable, 25 Beta and 25 Alpha [1].

**Highlights from the official announcement [1]**
- **Stable:** fine-grained kubelet API authorization. It gives least-privilege access to the kubelet API without the broad `nodes/proxy` permission.
- **Stable:** VolumeGroupSnapshot, for crash-consistent snapshots across several PVCs.
- **Stable:** mutable CSINode allocatable, so CSI drivers can update a node's volume limits dynamically.
- **Stable:** external signing of ServiceAccount tokens.
- **Beta:** resource health status. `allocatedResourcesStatus` in Pod status reports device health for both device plugins and DRA.
- **Alpha:** Workload Aware Scheduling. It adds a revised Workload API and a PodGroup API, with atomic all-or-nothing group scheduling.

**More detail from independent write-ups [3][4]**
- **Stable:** user namespaces in Pods, mutating admission policies (CEL-based, in place of webhooks), OCI volume source, the ProcMount option, PSI metrics via cgroup v2, node log query, and a faster SELinux volume relabel.
- **Beta:** DRA device taints and tolerations, DRA partitionable devices, DRA ResourceClaim status, constrained impersonation, `.kuberc` credential plugin policies, and stricter IP/CIDR validation.
- **Alpha:** manifest-based admission control configuration, user namespaces for hostNetwork pods, and HPA scale-to-zero for object and external metrics.
- **Removals and deprecations:** the `gitRepo` volume type is removed, and `service.spec.externalIPs` is deprecated [3].

**Caveats.** The dev.to guide [4] is a community write-up that is loosely worded in places. For example, it calls some items stable that the official post and [3] list as Beta or Alpha, so use the official post [1] as authoritative. The todea.co.kr page [3] also contains an odd reference to "Kubernetes 1.38", which I could not verify. I also read only the truncated first part of each page, so the lists above are not exhaustive. See the official release notes and changelog for the full list.

## Sources

1. [Kubernetes v1.36: ハル (Haru)](https://kubernetes.io/blog/2026/04/22/kubernetes-v1-36-release/)
2. [Kubernetes 1.36 release page](https://kubernetes.io/releases/1.36/)
3. [Kubernetes 1.36 'Haru': What Actually Matters in This Release](https://todea.co.kr/en/blog/kubernetes-1-36-release)
4. [What is New in Kubernetes 1.36: A Complete Guide to the Haru Release](https://dev.to/mechcloud_academy/what-is-new-in-kubernetes-136-a-complete-guide-to-the-haru-release-36d1)
