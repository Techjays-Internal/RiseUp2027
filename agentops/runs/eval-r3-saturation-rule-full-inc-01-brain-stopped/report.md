# Triage: inc-01-brain-stopped

**Alert:** BOS v1.5 server: preflight failed (brain unreachable)

**Summary:** The bos-v15-brain-1 container on staging exited cleanly with code 0 at 10:24:39Z, causing the preflight checks for brain to fail with connection refused.

## Hypotheses

1. **service_stopped** (confidence 0.95): The bos-v15-brain-1 container on staging stopped and exited with exit code 0.
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 0 | 0 | False | 2026-12-16T09:38:26.377803534Z | 2026-12-16T10:24:39.525198938Z`
   - evidence (get_events): `10:24:39 bos-v15-brain-1 stop`
   - evidence (get_events): `10:24:39 bos-v15-brain-1 die exit=0`
   - evidence (get_preflight): `FAIL  containers: brain exited (see server-ops show logs)`
   - evidence (get_preflight): `FAIL  brain: not reachable: <urlopen error [Errno 111] Connection refused>`
   - would confirm: Starting the bos-v15-brain-1 service restores all preflight health checks to PASS.
   - would rule out: If restarting bos-v15-brain-1 fails immediately due to runtime exceptions or configuration issues.

## Impact

- **affected:** bos-v15-brain-1 container (exited), BOS v1.5 staging preflight health check (brain unreachable)
- **checked healthy:** bos-v15-postgres-1, bos-v15-memory-1, bos-v15-salesops-api-1, bos-v15-mission-control-1, bos-v15-fake-model-1, host memory and disk space
- **changed for another reason:** Environment file .env modified for Memory store migration and restored at 09:12:02Z prior to brain container starting at 09:38:26Z
- **not checked:** staging-model environment

## Proposed fix

`restart_service` {"env": "staging", "service": "brain"}: The brain container is in an exited state and needs to be started again using docker compose.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r3-saturation-rule-full-inc-01-brain-stopped`.

**Escalate:** If the brain service crashes upon startup after running restart_service, escalate to sales-ops engineering to inspect application logs and verify configuration integrity.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (12 tool calls, 25.7 s, 4 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `list_sources({})`
6. `list_runbooks({})`
7. `get_preflight({"env": "staging"})`
8. `get_logs({"tail": 100, "env": "staging", "container": "bos-v15-brain-1"})`
9. `get_host({"env": "staging"})`
10. `get_logs({"env": "staging", "container": "bos-v15-brain-1", "tail": 200})`
11. `get_bos_queues({"env": "staging"})`
12. `propose_fix({"runbook": "restart_service", "params": {"env": "staging", "service": "brain"}, "reason": "The brain container is in an exited state and needs to be started again using docker compose."})`
