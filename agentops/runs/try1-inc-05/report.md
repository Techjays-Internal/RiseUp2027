# Triage: inc-05-brain-bad-config

**Alert:** BOS v1.5 server: preflight failed (brain unreachable)

**Summary:** The brain container (bos-v15-brain-1) exited and failed preflight because a recent configuration change set BRAIN_MEMORY_BACKEND=postgres-v2 in .env, which fails Pydantic validation on startup.

## Hypotheses

1. **bad_config_change** (confidence 0.98): A configuration edit to /opt/salesops-v15/bos-v1.5/.env set BRAIN_MEMORY_BACKEND=postgres-v2, which is rejected by Pydantic validation (memory_backend expects 'fixture' or 'bos'), causing bos-v15-brain-1 to crash on startup and fail preflight reachability checks.
   - evidence (get_changes): `2026-12-16T09:08:37Z config: .env BRAIN_MEMORY_BACKEND=postgres-v2 (Memory store migration, step 1)`
   - evidence (get_logs): `pydantic_core._pydantic_core.ValidationError: 1 validation error for Settings`
   - evidence (get_logs): `Input should be 'fixture' or 'bos' [type=literal_error, input_value='postgres-v2', input_type=str]`
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 5 | 1 | False | 2026-12-16T09:09:15.299352896Z | 2026-12-16T09:09:20.778048551Z`
   - evidence (get_preflight): `FAIL  brain: not reachable: <urlopen error [Errno 111] Connection refused>`
   - would confirm: Reverting .env to a supported value ('bos' or 'fixture') or running redeploy_release allows bos-v15-brain-1 to start and pass health and preflight checks.
   - would rule out: bos-v15-brain-1 continuing to fail startup even after setting a valid BRAIN_MEMORY_BACKEND value in .env.
2. **service_stopped** (confidence 0.15): bos-v15-brain-1 container crashed and exited due to repeated startup failures, resulting in port 5542 being closed.
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 5 | 1 | False | 2026-12-16T09:09:15.299352896Z | 2026-12-16T09:09:20.778048551Z`
   - evidence (get_preflight): `FAIL  containers: brain exited (see server-ops show logs)`
   - would confirm: Starting the container directly if configuration were valid.
   - would rule out: The root cause is invalid configuration (BRAIN_MEMORY_BACKEND=postgres-v2), so restarting without a config fix will fail again.

## Impact

- **affected:** bos-v15-brain-1 container (status exited, unhealthy, exit code 1), Brain preflight check (http://127.0.0.1:5542 connection refused)
- **checked healthy:** bos-v15-memory-1, bos-v15-salesops-api-1, bos-v15-mission-control-1, bos-v15-postgres-1, bos-v15-fake-model-1, Host memory (2676 MB available), Host CPU (load 0.65), Host disk (30.1% used)
- **changed for another reason:** 2026-12-16T09:04:18Z config: LOG_LEVEL=debug enabled for salesops (temporary, for a support ticket), 2026-12-16T09:08:03Z config: LOG_LEVEL back to info; debug log removed
- **not checked:** staging-model environment

## Proposed fix

`redeploy_release` {"env": "staging"}: Rebuilds the staging environment configuration from Parameter Store and the release bundle, undoing hand changes on the host (.env setting BRAIN_MEMORY_BACKEND=postgres-v2). restart_service is avoided because restarting with the broken configuration would cause the same startup crash.

Nothing has run. A person approves with `python -m agentops.gate.execute approve try1-inc-05`.

**Escalate:** If redeploying the release does not resolve the issue, escalate to the engineering team to confirm whether postgres-v2 memory backend support requires a code update or schema change before updating configuration.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (10 tool calls, 81.3 s, 6 model calls)

1. `list_sources({})`
2. `get_alarms({})`
3. `get_containers({"env": "staging"})`
4. `get_preflight({"env": "staging"})`
5. `get_events({"env": "staging"})`
6. `get_changes({"env": "staging"})`
7. `get_logs({"env": "staging", "container": "bos-v15-brain-1", "tail": 100})` (cut)
8. `list_runbooks({})`
9. `get_host({"env": "staging"})`
10. `propose_fix({"runbook": "redeploy_release", "params": {"env": "staging"}, "reason": "Rebuilds the staging environment configuration from Parameter Store and the release bundle, undoing hand changes on the host (.env setting BRAIN_MEMORY_BACKEND=postgres-v2). restart_service is avoided because restarting with the broken configuration would cause the same startup crash."})`
