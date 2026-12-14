# Triage: inc-05-brain-bad-config

**Alert:** BOS v1.5 server: preflight failed (brain unreachable)

**Summary:** Preflight failed on staging because the Brain container crashed due to an invalid environment variable BRAIN_MEMORY_BACKEND=postgres-v2 set during a manual config change.

## Hypotheses

1. **bad_config_change** (confidence 0.98): The bos-v15-brain-1 service failed to start because an invalid configuration value BRAIN_MEMORY_BACKEND=postgres-v2 was added to .env, failing Pydantic Settings validation.
   - evidence (get_changes): `2026-12-16T09:08:37Z config: .env BRAIN_MEMORY_BACKEND=postgres-v2 (Memory store migration, step 1)`
   - evidence (get_logs): `2026-12-16T09:08:47.232677189Z pydantic_core._pydantic_core.ValidationError: 1 validation error for Settings`
   - evidence (get_logs): `2026-12-16T09:08:47.232706088Z   Input should be 'fixture' or 'bos' [type=literal_error, input_value='postgres-v2', input_type=str]`
   - evidence (get_preflight): `  FAIL  brain: not reachable: <urlopen error [Errno 111] Connection refused>`
   - would confirm: Re-deploying the staging release to restore configuration from Parameter Store allows bos-v15-brain-1 to start and pass preflight health checks.
   - would rule out: Reverting .env to a supported value ('bos' or 'fixture') leaves bos-v15-brain-1 failing due to a separate crash reason.
2. **service_stopped** (confidence 0.85): The bos-v15-brain-1 container is in an exited state, making the Brain endpoint unreachable.
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 5 | 1 | False | 2026-12-16T09:09:15.299352896Z | 2026-12-16T09:09:20.778048551Z`
   - evidence (get_preflight): `  FAIL  containers: brain exited (see server-ops show logs)`
   - would confirm: The Brain container state is confirmed exited with exit code 1.
   - would rule out: The container starts up successfully and remains healthy.

## Impact

- **affected:** bos-v15-brain-1
- **checked healthy:** bos-v15-postgres-1, bos-v15-memory-1, bos-v15-salesops-api-1, bos-v15-mission-control-1, bos-v15-fake-model-1
- **changed for another reason:** bos-staging-disk-85 alarm crossed 85% threshold at 09:05:00 UTC, LOG_LEVEL was temporarily changed to debug for salesops and reverted
- **not checked:** staging-model environment services (bos-model-gateway-1, bos-model-llm-base-1, bos-model-llm-ft-1)

## Proposed fix

`redeploy_release` {"env": "staging"}: Redeploying the staging release rebuilds the host configuration from Parameter Store and the release bundle, undoing manual .env changes that broke Brain startup.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r1-baseline-inc-05-brain-bad-config`.

**Escalate:** If redeploy_release does not resolve the issue, verify if Parameter Store or release code needs updating to support postgres-v2 before setting BRAIN_MEMORY_BACKEND.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (8 tool calls, 26.4 s, 3 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_logs({"env": "staging", "container": "bos-v15-brain-1", "tail": 100})` (cut)
6. `get_preflight({"env": "staging"})`
7. `list_runbooks({})`
8. `propose_fix({"runbook": "redeploy_release", "params": {"env": "staging"}, "reason": "Redeploying the staging release rebuilds the host configuration from Parameter Store and the release bundle, undoing manual .env changes that broke Brain startup."})`
