# Triage: inc-01-brain-stopped

**Alert:** BOS v1.5 server: preflight failed (brain unreachable)

**Summary:** The bos-v15-brain-1 container stopped with exit code 0 at 10:24:39Z, causing the preflight check for the brain service to fail with a connection refused error. Other BOS services and databases remain healthy.

## Hypotheses

1. **service_stopped** (confidence 0.95): The bos-v15-brain-1 container stopped with exit code 0 and is in an exited state, making the brain service unreachable.
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 0 | 0 | False | 2026-12-16T09:38:26.377803534Z | 2026-12-16T10:24:39.525198938Z`
   - evidence (get_events): `10:24:38 bos-v15-brain-1 kill
10:24:39 bos-v15-brain-1 stop
10:24:39 bos-v15-brain-1 die exit=0`
   - evidence (get_preflight): `FAIL  brain: not reachable: <urlopen error [Errno 111] Connection refused>`
   - would confirm: Executing restart_service starts bos-v15-brain-1 and restores all preflight health checks to green.
   - would rule out: bos-v15-brain-1 failing to start or crashing immediately upon launch due to invalid configuration or missing dependencies.

## Impact

- **affected:** bos-v15-brain-1 on staging (exited/unhealthy, port 5542 unreachable)
- **checked healthy:** bos-v15-postgres-1, bos-v15-memory-1, bos-v15-salesops-api-1, bos-v15-mission-control-1, bos-v15-fake-model-1
- **changed for another reason:** Config file .env was updated at 2026-12-16T09:08:37Z and rolled back at 2026-12-16T09:12:02Z before brain started at 09:38:26Z
- **not checked:** staging-model environment

## Proposed fix

`restart_service` {"env": "staging", "service": "brain"}: Restart the stopped bos-v15-brain-1 container to bring the brain service back online.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r1-baseline-inc-01-brain-stopped`.

**Escalate:** If bos-v15-brain-1 fails to stay running after restart, check host system logs and Docker daemon events to identify the trigger behind the kill signal at 10:24:38Z.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (11 tool calls, 24.6 s, 4 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_logs({"env": "staging", "container": "bos-v15-brain-1", "tail": 100})`
6. `get_preflight({"env": "staging"})`
7. `list_runbooks({})`
8. `get_host({"env": "staging"})`
9. `get_bos_queues({"env": "staging"})`
10. `get_metrics({"env": "staging"})`
11. `propose_fix({"runbook": "restart_service", "params": {"env": "staging", "service": "brain"}, "reason": "Restart the stopped bos-v15-brain-1 container to bring the brain service back online."})`
