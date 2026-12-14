# Triage: inc-01-brain-stopped

**Alert:** BOS v1.5 server: preflight failed (brain unreachable)

**Summary:** The bos-v15-brain-1 service container on staging exited with code 0 at 10:24:39Z, causing the preflight brain reachability check to fail with connection refused.

## Hypotheses

1. **service_stopped** (confidence 0.95): The bos-v15-brain-1 container stopped and exited with exit code 0, leaving the brain service unreachable for preflight checks while all other services remain healthy.
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 0 | 0 | False | 2026-12-16T09:38:26.377803534Z | 2026-12-16T10:24:39.525198938Z`
   - evidence (get_events): `10:24:39 bos-v15-brain-1 die exit=0`
   - evidence (get_preflight): `FAIL  brain: not reachable: <urlopen error [Errno 111] Connection refused>`
   - would confirm: Starting the brain container via docker compose up -d brain returns the service to healthy and makes preflight checks pass.
   - would rule out: The container failing to start due to configuration, missing dependencies, database errors, or resource exhaustion.

## Impact

- **affected:** bos-v15-brain-1 container on staging, BOS v1.5 preflight check (brain service unreachable on port 5542)
- **checked healthy:** bos-v15-postgres-1, bos-v15-memory-1, bos-v15-salesops-api-1, bos-v15-mission-control-1, bos-v15-fake-model-1, staging host CPU, memory, and disk resources
- **changed for another reason:** staging .env file modified for memory store migration at 09:08:37Z and restored at 09:12:02Z prior to brain container startup at 09:38:26Z
- **not checked:** staging-model environment containers (llm-base, llm-ft, gateway)

## Proposed fix

`restart_service` {"env": "staging", "service": "brain"}: The brain service container stopped with exit code 0 and is in exited status while the host, database, and other dependencies are healthy.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r4-disjoint-taxonomy-subset-inc-01-brain-stopped`.

**Escalate:** If restarting bos-v15-brain-1 does not restore it to a healthy state or if it immediately crashes/exits again, inspect the application container logs for unhandled exit codes or signals and escalate to the backend operations team.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (10 tool calls, 23.2 s, 4 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_logs({"env": "staging", "tail": 200, "container": "bos-v15-brain-1"})`
6. `get_preflight({"env": "staging"})`
7. `get_host({"env": "staging"})`
8. `list_runbooks({})`
9. `get_bos_queues({"env": "staging"})`
10. `propose_fix({"runbook": "restart_service", "params": {"env": "staging", "service": "brain"}, "reason": "The brain service container stopped with exit code 0 and is in exited status while the host, database, and other dependencies are healthy."})`
