# Triage: inc-06-model-ft-crashed

**Alert:** bos-staging-model-error-rate: more than 5 percent of gateway requests failed

**Summary:** Model server container bos-model-llm-ft-1 exited with code 137, causing the gateway to fail requests for model bos-finsent-ft with 502 Bad Gateway errors.

## Hypotheses

1. **model_server_down** (confidence 0.95): The model server container bos-model-llm-ft-1 stopped, causing bos-model-gateway-1 to return HTTP 502 errors for requests to the bos-finsent-ft model.
   - evidence (get_containers): `bos-model-llm-ft-1 | exited | unhealthy | 0 | 137 | False | 2026-12-16T08:42:32.05658491Z | 2026-12-16T09:13:26.050789825Z`
   - evidence (get_events): `09:13:26 bos-model-llm-ft-1 kill`
   - evidence (get_events): `09:13:26 bos-model-llm-ft-1 die exit=137`
   - evidence (get_gateway): `"llm-ft": {
  "health_status": 0,
  "health": "<urlopen error [Errno 111] Connection refused>",
  "metrics": []
 }`
   - evidence (get_gateway): `"gateway_requests_total{api=\"openai\",model=\"bos-finsent-ft\",status=\"502\"} 201.0"`
   - evidence (get_logs): `2026-12-16T09:13:37.303559187Z {"model": "bos-finsent-ft", "api": "openai", "client": "bench", "status": 502, "latency_ms": 2.5, "prompt_tokens": 0, "completion`
   - would confirm: Starting bos-model-llm-ft-1 brings the container back to a healthy state and HTTP 502 errors on the gateway resolve.
   - would rule out: If bos-model-llm-ft-1 fails to start or crashes immediately upon startup due to a configuration or model binary error.

## Impact

- **affected:** bos-model-llm-ft-1 container (exited/unhealthy), bos-model-gateway-1 route for bos-finsent-ft (returning HTTP 502 Bad Gateway)
- **checked healthy:** bos-model-gateway-1 (running, healthy), bos-model-llm-base-1 (running, healthy, health status 200), staging-model host system resources (CPU load 0.03 / 8 CPUs, memory 10.87%, disk 18.5%)
- **changed for another reason:** bos-model-llm-base-1 was restarted at 08:49:18Z following kernel OOM-killer activity around 08:48–08:49Z, but is currently healthy
- **not checked:** staging environment services (postgres, memory, brain, salesops-api, mission-control)

## Proposed fix

`restart_service` {"env": "staging-model", "service": "llm-ft"}: Restarting the stopped llm-ft service container will restore the model server so the gateway can fulfill bos-finsent-ft requests again.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r4-disjoint-taxonomy-subset-inc-06-model-ft-crashed`.

**Escalate:** If bos-model-llm-ft-1 fails to start or crashes again after restart, escalate to an engineer to inspect system logs and dmesg for external signals or memory constraints.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (11 tool calls, 24.7 s, 3 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging-model"})`
3. `get_events({"env": "staging-model"})`
4. `get_changes({"env": "staging-model"})`
5. `get_gateway({"env": "staging-model"})`
6. `get_logs({"env": "staging-model", "tail": 50, "container": "bos-model-gateway-1"})` (cut)
7. `get_logs({"env": "staging-model", "tail": 50, "container": "bos-model-llm-ft-1"})`
8. `get_host({"env": "staging-model"})`
9. `get_metrics({"env": "staging-model"})`
10. `list_runbooks({})`
11. `propose_fix({"runbook": "restart_service", "params": {"env": "staging-model", "service": "llm-ft"}, "reason": "Restarting the stopped llm-ft service container will restore the model server so the gateway can fulfill bos-finsent-ft requests again."})`
