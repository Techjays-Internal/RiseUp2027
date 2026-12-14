# Triage: inc-06-model-ft-crashed

**Alert:** bos-staging-model-error-rate: more than 5 percent of gateway requests failed

**Summary:** The fine-tuned model server container bos-model-llm-ft-1 on staging-model exited with exit code 137, causing the model gateway to fail bos-finsent-ft requests with 502 errors.

## Hypotheses

1. **service_stopped** (confidence 0.95): The bos-model-llm-ft-1 container stopped after receiving a kill signal (exit code 137), leaving the model gateway unable to reach the fine-tuned LLM server.
   - evidence (get_containers): `bos-model-llm-ft-1 | exited | unhealthy | 0 | 137 | False | 2026-12-16T08:42:32.05658491Z | 2026-12-16T09:13:26.050789825Z`
   - evidence (get_events): `09:13:26 bos-model-llm-ft-1 kill`
   - evidence (get_events): `09:13:26 bos-model-llm-ft-1 die exit=137`
   - evidence (get_gateway): `"health": "<urlopen error [Errno 111] Connection refused>"`
   - evidence (get_logs): `2026-12-16T09:13:37.236914866Z {"model": "bos-finsent-ft", "api": "openai", "client": "bench", "status": 502, "latency_ms": 3.1, "prompt_tokens": 0, "completion`
   - would confirm: Restarting bos-model-llm-ft-1 brings the container to running/healthy state and restores gateway readiness.
   - would rule out: The container fails to start or continuously crashes after being restarted.
2. **model_server_down** (confidence 0.90): The llama.cpp server for the fine-tuned model (bos-finsent-ft) on port 8082 is unreachable, leading to gateway 502 connection refused errors.
   - evidence (get_gateway): `"ready_status": 503`
   - evidence (get_gateway): `gateway_requests_total{api="openai",model="bos-finsent-ft",status="502"} 201.0`
   - would confirm: Starting the model server allows connection on port 8082 and resolves 502 gateway errors.
   - would rule out: The model server is healthy and accepting TCP connections.

## Impact

- **affected:** staging-model: bos-model-llm-ft-1 container, staging-model: gateway requests for model bos-finsent-ft
- **checked healthy:** staging-model: bos-model-llm-base-1 container, staging-model: bos-model-gateway-1 container, staging-model host CPU, memory, and disk
- **changed for another reason:** staging-model host deployment at 2026-12-16T08:42:48Z, but bos-model-llm-ft-1 ran normally for 30 minutes post-deploy
- **not checked:** staging BOS environment containers

## Proposed fix

`restart_service` {"env": "staging-model", "service": "llm-ft"}: Restarting the stopped llm-ft service will bring the fine-tuned model server back online and clear gateway 502 errors.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r3-saturation-rule-full-inc-06-model-ft-crashed`.

**Escalate:** If restarting llm-ft fails or the container crashes again, escalate to the AI Platform team to inspect container termination causes.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (12 tool calls, 42.2 s, 4 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging-model"})`
3. `get_events({"env": "staging-model"})`
4. `get_changes({"env": "staging-model"})`
5. `get_gateway({"env": "staging-model"})`
6. `get_host({"env": "staging-model"})`
7. `get_logs({"container": "bos-model-gateway-1", "tail": 100, "env": "staging-model"})` (cut)
8. `get_logs({"env": "staging-model", "tail": 100, "container": "bos-model-llm-ft-1"})`
9. `list_runbooks({})`
10. `get_events({"env": "staging-model"})`
11. `get_metrics({"env": "staging-model"})`
12. `propose_fix({"runbook": "restart_service", "params": {"env": "staging-model", "service": "llm-ft"}, "reason": "Restarting the stopped llm-ft service will bring the fine-tuned model server back online and clear gateway 502 errors."})`
