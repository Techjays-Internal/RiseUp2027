# Triage: inc-06-model-ft-crashed

**Alert:** bos-staging-model-error-rate: more than 5 percent of gateway requests failed

**Summary:** Model server container `bos-model-llm-ft-1` exited (exit 137), causing incoming gateway requests for `bos-finsent-ft` to fail with HTTP 502 Bad Gateway and bringing down gateway ready status.

## Hypotheses

1. **model_server_down** (confidence 0.98): The fine-tuned model server container bos-model-llm-ft-1 exited after receiving a kill signal, causing gateway requests for model bos-finsent-ft to fail with HTTP 502 Bad Gateway.
   - evidence (get_containers): `bos-model-llm-ft-1 | exited | unhealthy | 0 | 137 | False | 2026-12-16T08:42:32.05658491Z | 2026-12-16T09:13:26.050789825Z`
   - evidence (get_events): `09:13:26 bos-model-llm-ft-1 kill`
   - evidence (get_events): `09:13:26 bos-model-llm-ft-1 die exit=137`
   - evidence (get_gateway): `"ready": "HTTP Error 503: Service Unavailable"`
   - evidence (get_gateway): `"health": "<urlopen error [Errno 111] Connection refused>"`
   - evidence (get_gateway): `"gateway_requests_total{api=\"openai\",model=\"bos-finsent-ft\",status=\"502\"} 201.0"`
   - evidence (get_logs): `2026-12-16T09:13:37.236914866Z {"model": "bos-finsent-ft", "api": "openai", "client": "bench", "status": 502, "latency_ms": 3.1, "prompt_tokens": 0, "completion`
   - would confirm: Restarting bos-model-llm-ft-1 restores connection on port 8082 and stops 502 Bad Gateway errors at the gateway.
   - would rule out: If restarting bos-model-llm-ft-1 fails due to corrupted files or invalid startup parameters.

## Impact

- **affected:** bos-model-llm-ft-1 container in staging-model (exited 137), gateway route for bos-finsent-ft (returning 502 Bad Gateway), staging-model gateway ready endpoint (returning 503 Service Unavailable)
- **checked healthy:** bos-model-llm-base-1 container in staging-model (running, healthy), bos-model-gateway-1 container in staging-model (running, healthy), staging-model host resources (CPU load 0.03, disk 18.5%, memory available 13.6GB)
- **changed for another reason:** bos-model-llm-base-1 container experienced OOM kills between 08:48:36Z and 08:49:01Z and restarted at 08:49:18Z, currently healthy
- **not checked:** BOS staging application stack (postgres, memory, brain, salesops-api)

## Proposed fix

`restart_service` {"env": "staging-model", "service": "llm-ft"}: Restart the exited bos-model-llm-ft-1 container in staging-model to resume serving requests for bos-finsent-ft.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r5-final-inc-06-model-ft-crashed`.

**Escalate:** Escalate to the Model Platform team if restarting bos-model-llm-ft-1 fails to initialize or crashes again.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (11 tool calls, 19.6 s, 3 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging-model"})`
3. `get_events({"env": "staging-model"})`
4. `get_changes({"env": "staging-model"})`
5. `get_gateway({"env": "staging-model"})`
6. `get_logs({"env": "staging-model", "container": "bos-model-gateway-1", "tail": 100})` (cut)
7. `get_logs({"container": "bos-model-llm-ft-1", "env": "staging-model", "tail": 100})`
8. `get_host({"env": "staging-model"})`
9. `get_metrics({"env": "staging-model"})`
10. `list_runbooks({})`
11. `propose_fix({"runbook": "restart_service", "params": {"env": "staging-model", "service": "llm-ft"}, "reason": "Restart the exited bos-model-llm-ft-1 container in staging-model to resume serving requests for bos-finsent-ft."})`
