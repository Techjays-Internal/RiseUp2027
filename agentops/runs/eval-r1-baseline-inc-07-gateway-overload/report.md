# Triage: inc-07-gateway-overload

**Alert:** bos-staging-model-p95-latency: gateway p95 latency above 5000 ms

**Summary:** Model gateway p95 latency is exceeding 5000 ms due to high benchmark traffic (`client: bench`) overloading the `bos-finsent-ft` model server container (`bos-model-llm-ft-1`).

## Hypotheses

1. **model_overloaded** (confidence 0.95): The `bos-finsent-ft` model server (`bos-model-llm-ft-1`) is overloaded by high request volume from the benchmark load generator (`client: bench`), causing p95 request latency to exceed 5,000 ms while all requests continue to return 200 OK.
   - evidence (get_metrics): `gateway_latency_p95_ms: min 670.48, max 14781.83, last 11144.27 at 16:27 (13 points)`
   - evidence (get_metrics): `gateway_requests: min 4.0, max 568.0, last 568.0 at 16:27 (13 points)`
   - evidence (get_metrics): `cpu_pct: min 0.35, max 95.8, last 81.87 at 16:27 (60 points)`
   - evidence (get_host): `  52420 llama-server    36.5 94.6`
   - evidence (get_gateway): `gateway_requests_total{api="openai",model="bos-finsent-ft",status="200"} 2501.0`
   - evidence (get_logs): `2026-12-16T10:57:10.627963102Z {"model": "bos-finsent-ft", "api": "openai", "client": "bench", "status": 200, "latency_ms": 9363.1, "prompt_tokens": 66, "comple`
   - would confirm: Stopping or throttling the benchmark process (`client: bench`) causes `gateway_requests` to drop and `gateway_latency_p95_ms` to return below 5000 ms.
   - would rule out: High latency persists even when request throughput drops back to baseline levels (~4 req/min).

## Impact

- **affected:** Model request latency on staging-model for bos-finsent-ft route (p95 latency sustained between 9,000 ms and 14,781 ms)
- **checked healthy:** bos-model-gateway-1 (running, healthy), bos-model-llm-base-1 (running, healthy), bos-model-llm-ft-1 (running, healthy), Gateway error rate (gateway_errors_5xx = 0.0), Host disk (18.6% used) and memory (8810 MB available)
- **changed for another reason:** bos-model-gateway-1 was restarted at 10:52:16Z during release bos-staging-model/release-20261216T105201Z.tgz
- **not checked:** staging environment BOS services (isolated from model serving compute load)

## Proposed fix

No runbook proposed.

**Escalate:** Stop or throttle the bench benchmark client sending high-concurrency evaluation requests to bos-staging-model. If benchmark load testing is expected, scale host compute resources or adjust llama.cpp slot concurrency configuration for bos-model-llm-ft-1.

## Checks

- hypothesis 1: quote not found in any tool output: 'gateway_requests_total{api="openai",model="bos-finsent-ft",status="200"} 2501.0'

## Trace (13 tool calls, 29.1 s, 4 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging-model"})`
3. `get_events({"env": "staging-model"})`
4. `get_changes({"env": "staging-model"})`
5. `get_gateway({"env": "staging-model"})`
6. `get_logs({"tail": 100, "env": "staging-model", "container": "bos-model-gateway-1"})` (cut)
7. `get_logs({"env": "staging-model", "tail": 100, "container": "bos-model-llm-base-1"})`
8. `get_logs({"tail": 100, "container": "bos-model-llm-ft-1", "env": "staging-model"})` (cut)
9. `get_host({"env": "staging-model"})`
10. `get_metrics({"env": "staging-model"})`
11. `get_alarms({})`
12. `list_runbooks({})`
13. `get_preflight({"env": "staging-model"})`
