# Triage: inc-08-gateway-key-rotated

**Alert:** BOS v1.5 server: Brain calls to the model gateway failing (401)

**Summary:** Brain calls to the model gateway are failing with HTTP 401 because GATEWAY_KEY_BRAIN was rotated in Parameter Store at 09:21:12Z, causing an authentication key mismatch with the running gateway container.

## Hypotheses

1. **credential_mismatch** (confidence 0.95): GATEWAY_KEY_BRAIN secret was rotated in Parameter Store, causing an authorization key mismatch for Brain requests to bos-model-gateway-1.
   - evidence (get_changes): `2026-12-16T09:21:12Z secrets: GATEWAY_KEY_BRAIN rotated in Parameter Store (quarterly rotation)`
   - evidence (get_gateway): `gateway_rejected_total{reason="auth"} 62.0`
   - would confirm: Reloading the model gateway client key list from Parameter Store stops the gateway_rejected_total{reason="auth"} counter from incrementing and allows Brain calls to succeed.
   - would rule out: Brain requests continuing to fail with HTTP 401 after reloading the gateway keys from Parameter Store.
2. **bad_config_change** (confidence 0.35): The staging Brain container environment configuration was not updated following secret rotation in Parameter Store.
   - evidence (get_changes): `2026-12-16T09:12:02Z rollback: .env restored`
   - would confirm: Inspecting bos-v15-brain-1 environment configuration shows an outdated GATEWAY_KEY_BRAIN token.
   - would rule out: Brain already having the updated rotated secret configured.

## Impact

- **affected:** Brain calls to model serving gateway (bos-model-gateway-1 failing with HTTP 401 Unauthorized / auth rejections)
- **checked healthy:** bos-v15-brain-1, bos-v15-memory-1, bos-v15-mission-control-1, bos-v15-salesops-api-1, bos-v15-postgres-1, bos-v15-fake-model-1, bos-model-gateway-1, bos-model-llm-base-1, bos-model-llm-ft-1
- **changed for another reason:** LOG_LEVEL set to debug on salesops at 09:04:18Z and restored to info at 09:08:03Z, .env restored on staging at 09:12:02Z following memory migration step, bos-model-llm-ft-1 container restarted at 09:16:02Z following OOM kill
- **not checked:** Gemini hosted routes (gemini-3.8-flash, gemini-3.5-flash-lite)

## Proposed fix

`reload_gateway_keys` {"env": "staging-model"}: Rebuilds the model gateway's client key list from Parameter Store and restarts the gateway container to pick up the newly rotated GATEWAY_KEY_BRAIN secret.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r3-saturation-rule-full-inc-08-gateway-key-rotated`.

**Escalate:** If reloading the gateway keys on staging-model does not clear the 401 errors, execute the redeploy_release runbook for environment 'staging' to ensure bos-v15-brain-1 also loads the updated GATEWAY_KEY_BRAIN secret from Parameter Store.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (20 tool calls, 32.9 s, 5 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_containers({"env": "staging-model"})`
6. `get_events({"env": "staging-model"})`
7. `get_changes({"env": "staging-model"})`
8. `get_logs({"env": "staging", "grep": "401|gateway|auth|key|unauthorized", "tail": 100, "container": "bos-v15-brain-1"})`
9. `get_logs({"tail": 100, "grep": "401|auth|brain|key|unauthorized", "container": "bos-model-gateway-1", "env": "staging-model"})`
10. `get_gateway({"env": "staging-model"})`
11. `get_bos_queues({"env": "staging"})`
12. `get_preflight({"env": "staging"})`
13. `list_runbooks({})`
14. `get_logs({"env": "staging", "container": "bos-v15-brain-1", "tail": 100})`
15. `get_logs({"tail": 100, "container": "bos-model-gateway-1", "env": "staging-model"})` (cut)
16. `get_host({"env": "staging"})`
17. `get_host({"env": "staging-model"})`
18. `get_metrics({"env": "staging-model"})`
19. `get_metrics({"env": "staging"})`
20. `propose_fix({"runbook": "reload_gateway_keys", "params": {"env": "staging-model"}, "reason": "Rebuilds the model gateway's client key list from Parameter Store and restarts the gateway container to pick up the newly rotated GATEWAY_KEY_BRAIN secret."})`
