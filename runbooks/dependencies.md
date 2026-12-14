# Downstream dependency problems (payments-gw, inventory-svc)
checkout-api calls payments-gw (external card processor) and inventory-svc (internal).

Slow dependency
- Signals: "payment call slow", "timed out after 10000ms", payments-gw p95_latency_ms high, while checkout-api cpu_pct and rps are normal.
- Check the payments-gw status feed in the logs (service=payments-gw).
- Actions: enable the payments circuit breaker / fallback, contact the vendor. Do not scale checkout-api; it will not help.

Rate limited by a dependency
- Signals: "429 Too Many Requests from payments-gw", our call rate near the documented limit (200 req/s).
- Actions: request a quota increase, add backoff and queueing for payment calls, throttle the traffic source (e.g. turn off a promo flag).

TLS / certificate errors
- Signals: "CERTIFICATE_VERIFY_FAILED", "certificate has expired". Check cert-manager logs for renewal failures.
- Actions: renew the certificate (`certctl renew payments-gw-tls`) and fix the renewal job.

inventory-svc unhealthy
- Signals: "503 from inventory-svc", "connection reset by peer". Check inventory-svc restarts and mem_pct; see memory runbook.
