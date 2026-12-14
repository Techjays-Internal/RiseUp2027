# Cluster infrastructure: DNS, cache, capacity
Name resolution (coredns), the redis cache, and running out of capacity.

DNS (coredns)
- Signals: "EAI_AGAIN" or "i/o timeout" resolving several different hostnames at once; coredns error_rate up; coredns readiness probes failing.
- If only one misspelt hostname fails with ENOTFOUND, it is a config problem, not DNS.
- Actions: restart or scale coredns (`kubectl -n kube-system rollout restart deploy/coredns`), check node resources.

Cache (redis, service "cache")
- Signals: "Connection refused" to cache:6379, cache hit_ratio 0, cache up=0, pod evicted. orders-db load rises as a side effect.
- Actions: reschedule / restart cache-0, check node memory pressure. Database slowness should recover once the cache is back.

Capacity
- Signals: rps far above normal, cpu_pct near 100, HorizontalPodAutoscaler "at maxReplicas", ingress upstream timeouts, no new error types and no recent deploy.
- Actions: raise maxReplicas / scale out (`kubectl scale`), enable rate limiting at the ingress if the traffic is abusive.
