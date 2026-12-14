# Triage: inc-05-brain-bad-config

**Alert:** BOS v1.5 server: preflight failed (brain unreachable)

**Summary:** The Brain container in staging failed to start and is unreachable during preflight because a recent manual edit to .env set BRAIN_MEMORY_BACKEND=postgres-v2, which fails Pydantic validation on startup.

## Hypotheses

1. **bad_config_change** (confidence 0.98): A manual configuration change to /opt/salesops-v15/bos-v1.5/.env set BRAIN_MEMORY_BACKEND=postgres-v2, which is an unsupported setting value according to bos-v15-brain-1's Pydantic schema validation, causing the container to crash on startup.
   - evidence (get_changes): `2026-12-16T09:08:37Z config: .env BRAIN_MEMORY_BACKEND=postgres-v2 (Memory store migration, step 1)`
   - evidence (get_changes): `"/opt/salesops-v15/bos-v1.5/.env": "2026-12-16T09:08:37Z"`
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 5 | 1 | False | 2026-12-16T09:09:15.299352896Z | 2026-12-16T09:09:20.778048551Z`
   - evidence (get_logs): `pydantic_core._pydantic_core.ValidationError: 1 validation error for Settings`
   - evidence (get_logs): `memory_backend`
   - evidence (get_logs): `  Input should be 'fixture' or 'bos' [type=literal_error, input_value='postgres-v2', input_type=str]`
   - evidence (get_preflight): `  FAIL  brain: not reachable: <urlopen error [Errno 111] Connection refused>`
   - would confirm: Redeploying the release or reverting BRAIN_MEMORY_BACKEND in .env to a supported value ('bos' or 'fixture') allows bos-v15-brain-1 to pass validation and start up.
   - would rule out: Finding that postgres-v2 is valid under current Brain code and the container exit was caused by a different unhandled exception.
2. **service_stopped** (confidence 0.02): The bos-v15-brain-1 container stopped due to an isolated container runtime failure unrelated to configuration.
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 5 | 1 | False | 2026-12-16T09:09:15.299352896Z | 2026-12-16T09:09:20.778048551Z`
   - would confirm: Starting the container with its current configuration resolves the issue.
   - would rule out: The container immediately crashing upon restart due to the invalid setting validation error.

## Impact

- **affected:** bos-v15-brain-1 container (exited with exit code 1, unhealthy), BOS v1.5 preflight check (brain unreachable)
- **checked healthy:** bos-v15-memory-1, bos-v15-mission-control-1, bos-v15-salesops-api-1, bos-v15-postgres-1, bos-v15-fake-model-1, host disk (30.1% used), host memory (2676 MB available), host CPU load (0.65 on 2 CPUs)
- **changed for another reason:** bos-v15-memory-migrate-1 (one-off job exited normally with code 0 at 09:08:41Z), salesops LOG_LEVEL temporary debug toggled at 09:04:18Z and restored to info at 09:08:03Z
- **not checked:** staging-model environment services

## Proposed fix

`redeploy_release` {"env": "staging"}: Redeploying the environment release rebuilds configuration from Parameter Store and the release bundle, undoing the invalid manual .env edit.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r5-final-inc-05-brain-bad-config`.

**Escalate:** Escalate to the engineering or SalesOps team to confirm whether support for BRAIN_MEMORY_BACKEND=postgres-v2 requires a code release updating the Settings Pydantic schema before changing configuration.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (9 tool calls, 26.2 s, 4 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_logs({"container": "bos-v15-brain-1", "tail": 100, "env": "staging"})` (cut)
6. `get_preflight({"env": "staging"})`
7. `list_runbooks({})`
8. `get_host({"env": "staging"})`
9. `propose_fix({"runbook": "redeploy_release", "params": {"env": "staging"}, "reason": "Redeploying the environment release rebuilds configuration from Parameter Store and the release bundle, undoing the invalid manual .env edit."})`
