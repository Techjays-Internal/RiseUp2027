# Triage: inc-05-brain-bad-config

**Alert:** BOS v1.5 server: preflight failed (brain unreachable)

**Summary:** The brain container (bos-v15-brain-1) on staging failed preflight because a recent configuration change set BRAIN_MEMORY_BACKEND=postgres-v2 in .env, which is not an allowed Pydantic choice ('fixture' or 'bos') for Brain's Settings.

## Hypotheses

1. **bad_config_change** (confidence 0.98): A manual edit to /opt/salesops-v15/bos-v1.5/.env set BRAIN_MEMORY_BACKEND=postgres-v2, causing bos-v15-brain-1 to crash on startup with a Pydantic ValidationError.
   - evidence (get_changes): `2026-12-16T09:08:37Z config: .env BRAIN_MEMORY_BACKEND=postgres-v2 (Memory store migration, step 1)`
   - evidence (get_logs): `2026-12-16T09:08:59.238645872Z pydantic_core._pydantic_core.ValidationError: 1 validation error for Settings`
   - evidence (get_logs): `2026-12-16T09:08:59.238656055Z   Input should be 'fixture' or 'bos' [type=literal_error, input_value='postgres-v2', input_type=str]`
   - evidence (get_preflight): `  FAIL  brain: not reachable: <urlopen error [Errno 111] Connection refused>`
   - would confirm: Redeploying the release or reverting BRAIN_MEMORY_BACKEND to 'bos' or 'fixture' allows bos-v15-brain-1 to start cleanly.
   - would rule out: The container starts successfully with BRAIN_MEMORY_BACKEND=postgres-v2 or fails due to database connectivity/OOM.
2. **service_stopped** (confidence 0.70): The bos-v15-brain-1 service container is exited and unhealthy following startup crashes.
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 5 | 1 | False | 2026-12-16T09:09:15.299352896Z | 2026-12-16T09:09:20.778048551Z`
   - would confirm: Container status reports exited with exit code 1.
   - would rule out: The container is running and passing health checks.

## Impact

- **affected:** bos-v15-brain-1, BOS v1.5 staging preflight brain check
- **checked healthy:** bos-v15-memory-1, bos-v15-mission-control-1, bos-v15-salesops-api-1, bos-v15-postgres-1, bos-v15-fake-model-1, host memory and disk space
- **changed for another reason:** /opt/salesops-v15/bos-v1.5/.env modified at 2026-12-16T09:08:37Z, bos-v15-memory-migrate-1 completed at 2026-12-16T09:08:41Z
- **not checked:** staging-model environment containers and gateway routes

## Proposed fix

`redeploy_release` {"env": "staging"}: redeploy_release rebuilds configuration from Parameter Store and the release bundle, reversing invalid manual edits to .env without restarting a broken container config.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r3-saturation-rule-full-inc-05-brain-bad-config`.

**Escalate:** If postgres-v2 is an intended new memory backend, escalate to the application team to add 'postgres-v2' to Brain's Pydantic Settings schema before applying the configuration.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (9 tool calls, 37.6 s, 4 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_logs({"tail": 100, "env": "staging", "container": "bos-v15-brain-1"})` (cut)
6. `get_preflight({"env": "staging"})`
7. `list_runbooks({})`
8. `get_host({"env": "staging"})`
9. `propose_fix({"runbook": "redeploy_release", "params": {"env": "staging"}, "reason": "redeploy_release rebuilds configuration from Parameter Store and the release bundle, reversing invalid manual edits to .env without restarting a broken container config."})`
