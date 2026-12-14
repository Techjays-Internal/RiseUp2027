# Triage: inc-07-gateway-overload

**Alert:** bos-staging-model-p95-latency: gateway p95 latency above 5000 ms

**Summary:** The bos-model-llm-ft-1 model server is healthy but overloaded by high-concurrency requests from benchmark traffic (client: bench), causing gateway p95 latency to exceed 14,000 ms.

## Hypotheses

1. **model_overloaded** (confidence 0.95): The bos-finsent-ft model server (bos-model-llm-ft-1) is healthy but receives more benchmark requests than it can serve concurrently, causing p95 latency to spike past 14,000 ms.
   - evidence (get_metrics): `gateway_latency_p95_ms: min 670.48, max 14781.83, last 11144.27 at 16:27 (13 points)`
   - evidence (get_metrics): `gateway_requests: min 4.0, max 568.0, last 568.0 at 16:27 (13 points)`
   - evidence (get_gateway): `gateway_requests_total{api="openai",model="bos-finsent-ft",status="200"} 2501.0`
   - evidence (get_gateway): `gateway_request_seconds_sum{api="openai",model="bos-finsent-ft"} 25324.839344072938`
   - evidence (get_logs): `{"model": "bos-finsent-ft", "api": "openai", "client": "bench", "status": 200, "latency_ms": 9363.1, "prompt_tokens": 66, "completion_tokens": 3, "cost_usd": 0.`
   - evidence (get_host): `52420 llama-server    36.5 94.6`
   - would confirm: Gateway p95 latency drops below 5000 ms once the benchmark client (bench) stops sending high-volume requests.
   - would rule out: Latency remains above 5000 ms after benchmark traffic ceases or if bos-model-llm-ft-1 begins returning 5xx errors or failing health checks.

## Impact

- **affected:** bos-staging-model-p95-latency, bos-finsent-ft route response times
- **checked healthy:** bos-model-gateway-1, bos-model-llm-base-1, bos-model-llm-ft-1 health check, staging-model host memory and disk
- **changed for another reason:** bos-model-gateway-1 restarted at 10:52:16Z during release deployment release-20261216T105201Z.tgz
- **not checked:** hosted Gemini API routes (gemini-3.8-flash, gemini-3.5-flash-lite)

## Proposed fix

No runbook proposed.

**Escalate:** Contact the team running the load benchmark (client: bench) to stop or rate-limit their test suite, or configure request rate limits on the model gateway.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (15 tool calls, 31.0 s, 4 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging-model"})`
3. `get_events({"env": "staging-model"})`
4. `get_changes({"env": "staging-model"})`
5. `get_gateway({"env": "staging-model"})`
6. `get_logs({"env": "staging-model", "tail": 100, "container": "bos-model-gateway-1"})` (cut)
7. `get_logs({"container": "bos-model-llm-base-1", "tail": 50, "env": "staging-model"})`
8. `get_logs({"env": "staging-model", "tail": 50, "container": "bos-model-llm-ft-1"})` (cut)
9. `get_host({"env": "staging-model"})`
10. `get_metrics({"env": "staging-model"})`
11. `list_runbooks({})`
12. `get_logs({"tail": 50, "container": "bos-model-gateway-1", "grep": "routes|config|start|bench", "env": "staging-model"})` (cut)
13. `get_logs({"env": "staging-model", "grep": "slots|n_parallel|n_ctx|threads", "tail": 50, "container": "bos-model-llm-ft-1"})`
14. `get_containers({"env": "staging"})`
15. `get_logs({"env": "staging", "container": "bos-v15-brain-1", "tail": 50})`
