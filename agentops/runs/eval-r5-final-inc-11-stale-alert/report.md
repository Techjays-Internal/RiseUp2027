# Triage: inc-11-stale-alert

**Alert:** BOS v1.5 server: brain events stuck (raised 40 minutes ago)

**Summary:** The brain events stuck alert is stale. A temporary memory backend configuration change at 09:08:37Z was rolled back at 09:12:02Z, and the brain service was restarted at 09:38:26Z. Currently all containers are running healthy, all 10 preflight checks pass, and the event queues are clear.

## Hypotheses

1. **no_fault_found** (confidence 0.95): The alert 'brain events stuck' is stale; the brain container was restarted after configuration rollback and all queues are currently empty and healthy.
   - evidence (get_containers): `bos-v15-brain-1 | running | healthy | 0 | 0 | False | 2026-12-16T09:38:26.377803534Z | 2026-12-16T09:37:00.936312338Z`
   - evidence (get_preflight): `PASS  10 of 10 checks green`
   - evidence (get_bos_queues): `"events_by_status": {}`
   - evidence (get_bos_queues): `"failed_reasons": []`
   - would confirm: Preflight green, container healthy, and events queue empty (confirmed).
   - would rule out: Events accumulating in bos_queues with failed reasons or non-zero status counts.
2. **bad_config_change** (confidence 0.80): A temporary configuration change setting BRAIN_MEMORY_BACKEND=postgres-v2 at 09:08:37Z caused brain event processing issues until it was rolled back at 09:12:02Z.
   - evidence (get_changes): `2026-12-16T09:08:37Z config: .env BRAIN_MEMORY_BACKEND=postgres-v2 (Memory store migration, step 1)`
   - evidence (get_changes): `2026-12-16T09:12:02Z rollback: .env restored`
   - would confirm: Logs showing brain event processing failures during the window when BRAIN_MEMORY_BACKEND=postgres-v2 was active.
   - would rule out: Event processing functioning normally under postgres-v2 configuration.

## Impact

- **affected:** none
- **checked healthy:** bos-v15-brain-1, bos-v15-memory-1, bos-v15-postgres-1, bos-v15-salesops-api-1, bos-v15-mission-control-1, staging preflight checks, staging host metrics
- **changed for another reason:** config: .env restored at 2026-12-16T09:12:02Z, bos-v15-brain-1 restarted at 2026-12-16T09:38:26.377803534Z
- **not checked:** staging-model environment

## Proposed fix

No runbook proposed.

**Escalate:** Acknowledge and clear the stale alarm in CloudWatch / alerting systems. No container restarts or code changes are required as preflight checks and event queues are healthy.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (13 tool calls, 21.0 s, 5 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_bos_queues({"env": "staging"})`
6. `get_preflight({"env": "staging"})`
7. `get_logs({"container": "bos-v15-brain-1", "env": "staging", "tail": 100})`
8. `get_logs({"tail": 100, "grep": ".*", "container": "bos-v15-brain-1", "env": "staging"})`
9. `get_logs({"env": "staging", "tail": 100, "container": "bos-v15-memory-1"})` (cut)
10. `get_host({"env": "staging"})`
11. `get_metrics({"env": "staging"})`
12. `list_runbooks({})`
13. `get_alarms({})`
