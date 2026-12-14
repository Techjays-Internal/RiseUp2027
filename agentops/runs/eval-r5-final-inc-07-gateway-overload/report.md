# Triage: inc-07-gateway-overload

**Alert:** bos-staging-model-p95-latency: gateway p95 latency above 5000 ms

**Summary:** Gateway P95 latency spiked up to 14,781 ms because the bos-model-llm-ft-1 model server running bos-finsent-ft is overloaded by a high-volume benchmark workload (client: bench), driving host CPU utilization to 95.8%.

## Hypotheses

1. **model_overloaded** (confidence 0.95): The bos-model-llm-ft-1 model server running bos-finsent-ft is overloaded by a high-volume benchmark workload (client: bench), driving host CPU utilization to 95.8% and gateway P95 latency above 14,000 ms.
   - evidence (get_metrics): `gateway_latency_p95_ms: min 670.48, max 14781.83, last 11144.27 at 16:27 (13 points)`
   - evidence (get_metrics): `cpu_pct: min 0.35, max 95.8, last 81.87 at 16:27 (60 points)`
   - evidence (get_host): `  52420 llama-server    36.5 94.6`
   - evidence (get_gateway): `gateway_requests_total{api="openai",model="bos-finsent-ft",status="200"} 2501.0`
   - evidence (get_gateway): `gateway_request_seconds_sum{api="openai",model="bos-finsent-ft"} 25324.839344072938`
   - evidence (get_logs): `2026-12-16T10:57:10.897031777Z {"model": "bos-finsent-ft", "api": "openai", "client": "bench", "status": 200, "latency_ms": 9425.9, "prompt_tokens": 68, "comple`
   - would confirm: P95 gateway latency drops below the 5000 ms threshold when benchmark traffic from client 'bench' ceases or is throttled.
   - would rule out: P95 gateway latency remains above 5000 ms even when request rate drops to baseline level.

## Impact

- **affected:** bos-model-gateway-1 p95 latency for bos-finsent-ft model route (>14,000 ms)
- **checked healthy:** bos-model-gateway-1 container status and health, bos-model-llm-base-1 container status and health, bos-model-llm-ft-1 container status and health, host memory available (8810 MB available), host disk usage (18.6% used)
- **changed for another reason:** bos-model-gateway-1 restarted at 10:52:16Z following release bos-staging-model/release-20261216T105201Z.tgz
- **not checked:** staging environment services (postgres, brain, salesops-api)

## Proposed fix

No runbook proposed.

**Escalate:** Notify the team running the benchmark client ('client: bench') to pause or rate-limit test traffic to staging-model. If benchmark load is expected, increase model server parallel slot capacity or scale host compute.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (12 tool calls, 26.8 s, 5 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging-model"})`
3. `get_events({"env": "staging-model"})`
4. `get_changes({"env": "staging-model"})`
5. `get_gateway({"env": "staging-model"})`
6. `get_host({"env": "staging-model"})`
7. `get_logs({"container": "bos-model-gateway-1", "env": "staging-model", "tail": 100})` (cut)
8. `get_logs({"env": "staging-model", "tail": 50, "container": "bos-model-llm-base-1"})`
9. `get_metrics({"env": "staging-model"})`
10. `list_runbooks({})`
11. `get_logs({"env": "staging-model", "container": "bos-model-llm-ft-1", "tail": 50})` (cut)
12. `get_logs({"env": "staging-model", "grep": "bench", "container": "bos-model-gateway-1", "tail": 20})`
