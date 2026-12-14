# Kubernetes v1.38 "The Lotus of the Heart" – new features

**Summary:** The most recent release is Kubernetes v1.38, "The Lotus of the Heart", released on 16 December 2026 [1][2][3]. It has 69 enhancements: 12 Stable, 28 Beta and 29 Alpha [1]. The release lead said the main theme was resource optimization [3].

**Highlights from the official announcement [1]**
- **Stable: Pod-level resources and in-place Pod-level resize.** You can set a shared CPU, memory and hugepages budget with `spec.resources`. You can also resize it without recreating the Pod. Both are on by default on Linux nodes. If your nodes use LimitedSwap, read about the swap behavior change before upgrading.
- **Stable: DRA partitionable devices.** Dynamic Resource Allocation (DRA) drivers can advertise partitions of a device, such as a GPU. The scheduler avoids allocating conflicting partitions together. Network World adds two more DRA features going Stable: consumable capacity and device binding conditions [3].
- **Stable: WebSocket streaming in kubectl.** `exec`, `attach`, `cp` and `port-forward` now use WebSockets, with SPDY as a fallback. The opt-out environment variables are removed.
- **Stable: Streaming list for informers.** This reduces API server memory use on large lists. In a 5000-node scale test, P99 latency for the streamed pod list fell from 60 seconds to about 30 seconds.
- **Stable: kuberc.** The announcement text I could read was cut off, so I can't give details.
- **Beta: Workload-aware scheduling.** Topology-aware scheduling, the CompositePodGroup API and Job integration (`spec.scheduling`) move to Beta. It is still opt-in. Gang scheduling and workload-aware preemption reached Beta in v1.37.
- **Alpha: Dynamic Pods.** The `DynamicContainers` feature gate lets you add and remove containers in a running Pod through the new `pods/dynamic` subresource. `DynamicNodeLocalEphemeralVolumes` extends this to node-local ephemeral volumes such as `emptyDir`, `configMap` and `secret`.

**Networking, from Network World [3]**
- An opt-in userspace TCP proxy (KEP-6032) lets nftables-based kube-proxy support localhost access to NodePort services. It covers IPv4 and IPv6 but not UDP or SCTP.
- Network-isolated pod sandboxes (KEP-6313, Alpha) let Pods opt out of the default cluster network. Only a loopback interface is available at first.
- Kubernetes is moving toward nftables as the default kube-proxy backend, and the project has detailed plans to retire the IPVS backend.

**Caveats:** The full feature list is long, and I read only part of the official post because it was truncated. See the official release notes for everything, including deprecations and removals. The Kubernetes release schedule page confirms the 16 December release date [2].

## Sources

1. [Kubernetes v1.38: The Lotus of the Heart](https://kubernetes.io/blog/2026/12/16/kubernetes-v1-38-release/)
2. [Kubernetes v1.38 Release Information](https://www.kubernetes.dev/resources/release/)
3. [Kubernetes 1.38 advances resource optimization and cluster networking (Network World)](https://www.networkworld.com/article/4262598/kubernetes-1-38-advances-resource-optimization-and-cluster-networking.html)
