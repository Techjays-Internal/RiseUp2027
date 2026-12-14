# Triage: inc-01-brain-stopped

**Alert:** BOS v1.5 server: preflight failed (brain unreachable)

**Summary:** Preflight check failed on staging because the `bos-v15-brain-1` container has exited with status 0, leaving the Brain service unreachable at http://127.0.0.1:5542.

## Hypotheses

1. **service_stopped** (confidence 0.95): The `bos-v15-brain-1` container stopped/exited (exit code 0) and is not running, causing connection refused on port 5542.
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 0 | 0 | False | 2026-12-16T08:46:21.6092205Z | 2026-12-16T08:50:50.149256099Z`
   - evidence (get_preflight): `  FAIL  containers: brain exited (see server-ops show logs)`
   - evidence (get_preflight): `  FAIL  brain: not reachable: <urlopen error [Errno 111] Connection refused>`
   - would confirm: Starting the container via `docker compose up -d brain` brings the service back online and green in preflight.
   - would rule out: If restarting the container causes it to fail immediately on start due to missing configuration or database errors.
2. **out_of_memory** (confidence 0.05): The `bos-v15-brain-1` container exited due to host memory exhaustion.
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 0 | 0 | False | 2026-12-16T08:46:21.6092205Z | 2026-12-16T08:50:50.149256099Z`
   - evidence (get_host): `"MemAvailable": 2653`
   - would confirm: Kernel dmesg or syslog shows an OOM killer event for process `brain` at 08:50:50Z.
   - would rule out: Host metric shows 2653 MB available memory, `kernel_oom` list is empty, and container `oom_killed` flag is False.

## Impact

- **affected:** bos-v15-brain-1 container status exited / unhealthy, Brain HTTP endpoint http://127.0.0.1:5542 unreachable
- **checked healthy:** bos-v15-postgres-1, bos-v15-memory-1, bos-v15-salesops-api-1, bos-v15-mission-control-1, bos-v15-fake-model-1, Host memory, disk, and CPU load
- **changed for another reason:** /opt/salesops-v15/bos-v1.5/.env modified at 2026-12-16T08:46:17Z
- **not checked:** staging-model environment containers and model server routes

## Proposed fix

`restart_service` {"env": "staging", "service": "brain"}: Container bos-v15-brain-1 is stopped and needs to be started again using docker compose up -d brain.

Nothing has run. A person approves with `python -m agentops.gate.execute approve try3-inc-01`.

**Escalate:** If restarting bos-v15-brain-1 fails or if the container exits immediately after restarting, escalate to sales-ops engineering to review the Brain application entrypoint and logs.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (17 tool calls, 120.4 s, 10 model calls)

1. `list_sources({})`
2. `get_alarms({})`
3. `list_runbooks({})`
4. `get_containers({"env": "staging"})`
5. `get_preflight({"env": "staging"})`
6. `get_events({"env": "staging"})`
7. `get_changes({"env": "staging"})`
8. `get_logs({"tail": 100, "container": "bos-v15-brain-1", "env": "staging"})`
9. `get_logs({"env": "staging", "container": "bos-v15-brain-1", "tail": 200})`
10. `get_host({"env": "staging"})`
11. `get_bos_queues({"env": "staging"})`
12. `get_logs({"container": "bos-v15-salesops-api-1", "tail": 50, "env": "staging"})` (cut)
13. `get_logs({"env": "staging", "tail": 50, "container": "bos-v15-mission-control-1"})`
14. `get_metrics({"env": "staging"})`
15. `get_logs({"env": "staging", "tail": 20, "container": "bos-v15-memory-1"})`
16. `get_logs({"env": "staging", "tail": 20, "container": "bos-v15-postgres-1"})`
17. `propose_fix({"runbook": "restart_service", "params": {"env": "staging", "service": "brain"}, "reason": "Container bos-v15-brain-1 is stopped and needs to be started again using docker compose up -d brain."})`
