# General triage
How to start any page: scope it, find when it started, then look for what changed.

1. Confirm the alert: check the alerted metric and its neighbours (error_rate, p95_latency_ms, rps, cpu_pct) on the alerted service.
2. Find the start time: the minute the metric left its baseline.
3. Look for change near that time: deploys, config changes, feature flags, traffic.
4. Separate cause from symptom: errors in checkout-api often come from a dependency (payments-gw, inventory-svc, orders-db, cache, coredns). Follow the error messages to the dependency and check its metrics.
5. Ignore steady background noise: if a WARN appears at the same rate before and after the start time, it is not the cause.
6. 4xx vs 5xx: client errors (4xx) from a single client are usually not an incident.

Escalate to the owning team if the cause is outside your service.
