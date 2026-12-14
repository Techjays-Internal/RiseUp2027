# Triage: inc-08-gateway-key-rotated

**Alert:** BOS v1.5 server: Brain calls to the model gateway failing (401)

**Summary:** Brain calls to the model gateway are failing with HTTP 401 because GATEWAY_KEY_BRAIN was rotated in Parameter Store at 09:21:12Z, while the gateway container has not reloaded its authorized key list.

## Hypotheses

1. **credential_mismatch** (confidence 0.95): The GATEWAY_KEY_BRAIN secret was rotated in Parameter Store, creating a credential mismatch with the active gateway process.
   - evidence (get_changes): `2026-12-16T09:21:12Z secrets: GATEWAY_KEY_BRAIN rotated in Parameter Store (quarterly rotation)`
   - evidence (get_gateway): `gateway_rejected_total{reason="auth"} 62.0`
   - would confirm: Model gateway logs show HTTP 401 unauthenticated requests from Brain following the Parameter Store rotation at 09:21:12Z.
   - would rule out: Brain calls to the gateway succeed with HTTP 200 OK after key reloading.

## Impact

- **affected:** Brain communication with model gateway, bos-model-gateway-1 key validation
- **checked healthy:** bos-v15-brain-1, bos-v15-memory-1, bos-v15-mission-control-1, bos-v15-salesops-api-1, bos-v15-postgres-1, bos-model-llm-base-1, bos-model-llm-ft-1
- **changed for another reason:** bos-v15-memory-migrate-1 completed step 1 migration and exited 0 at 09:12:05Z, bos-model-llm-ft-1 restarted at 09:16:02Z
- **not checked:** hosted Gemini routes

## Proposed fix

`reload_gateway_keys` {"env": "staging-model"}: Rebuilds the model gateway client key list from Parameter Store and restarts the gateway container so it recognizes the newly rotated key.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r5-final-inc-08-gateway-key-rotated`.

**Escalate:** If 401 errors persist after running reload_gateway_keys, verify whether bos-v15-brain-1 on staging requires a container restart or config reload to fetch the new key from Parameter Store.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (16 tool calls, 20.1 s, 5 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_containers({"env": "staging-model"})`
6. `get_events({"env": "staging-model"})`
7. `get_changes({"env": "staging-model"})`
8. `get_logs({"env": "staging", "container": "bos-v15-brain-1", "tail": 100, "grep": "401|gateway|unauthorized|auth|error"})`
9. `get_logs({"env": "staging-model", "container": "bos-model-gateway-1", "grep": "401|unauthorized|auth|brain|key", "tail": 100})`
10. `get_gateway({"env": "staging-model"})`
11. `get_preflight({"env": "staging"})`
12. `list_runbooks({})`
13. `get_logs({"container": "bos-v15-brain-1", "tail": 50, "env": "staging"})`
14. `get_logs({"container": "bos-model-gateway-1", "env": "staging-model", "tail": 50})` (cut)
15. `get_logs({"container": "bos-model-gateway-1", "env": "staging-model", "grep": "401|auth|reject", "tail": 100})`
16. `propose_fix({"runbook": "reload_gateway_keys", "params": {"env": "staging-model"}, "reason": "Rebuilds the model gateway client key list from Parameter Store and restarts the gateway container so it recognizes the newly rotated key."})`
