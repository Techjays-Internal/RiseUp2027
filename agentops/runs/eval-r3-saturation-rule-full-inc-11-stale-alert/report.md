# Triage: inc-11-stale-alert

**Alert:** BOS v1.5 server: brain events stuck (raised 40 minutes ago)

**Summary:** The alert 'brain events stuck' raised ~40 minutes ago is stale. The brain service restarted cleanly at 09:38:26Z after a config rollback, all preflight checks pass, and the event processing queue is currently empty with no failed jobs.

## Hypotheses

1. **no_fault_found** (confidence 0.95): The alert is stale; the brain event queue is currently empty and all staging services and metrics are healthy following a previous config rollback.
   - evidence (get_bos_queues): `"events_by_status": {}`
   - evidence (get_bos_queues): `"failed_reasons": []`
   - evidence (get_preflight): `PASS  10 of 10 checks green`
   - evidence (get_containers): `bos-v15-brain-1 | running | healthy | 0 | 0 | False | 2026-12-16T09:38:26.377803534Z | 2026-12-16T09:37:00.936312338Z`
   - evidence (get_metrics): `cpu_pct: min 12.76, max 99.33, last 14.73 at 15:52 (60 points)`
   - evidence (get_changes): `2026-12-16T09:12:02Z rollback: .env restored`
   - would confirm: Confirming that new brain processing events posted to the service process immediately to completion without delays.
   - would rule out: Any stuck or backlogged events appearing in the get_bos_queues output or container health degradation.

## Impact

- **affected:** none
- **checked healthy:** bos-v15-brain-1, bos-v15-postgres-1, bos-v15-memory-1, bos-v15-salesops-api-1, bos-v15-mission-control-1, bos-v15-fake-model-1, bos-v15 brain event queue, host CPU, memory, and disk
- **changed for another reason:** /opt/salesops-v15/bos-v1.5/.env restored via rollback at 09:12:02Z
- **not checked:** staging-model environment (not present in this incident)

## Proposed fix

No runbook proposed.

**Escalate:** Acknowledge and silence the stale alert. No operational intervention is required since all preflight checks pass, container statuses are healthy, host resources are normal, and the event queue is clear.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (15 tool calls, 23.2 s, 5 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_bos_queues({"env": "staging"})`
6. `get_preflight({"env": "staging"})`
7. `get_host({"env": "staging"})`
8. `get_logs({"tail": 100, "container": "bos-v15-brain-1", "env": "staging"})`
9. `list_runbooks({})`
10. `get_logs({"container": "bos-v15-brain-1", "tail": 200, "env": "staging"})`
11. `get_logs({"env": "staging", "container": "bos-v15-salesops-api-1", "tail": 200})`
12. `get_logs({"env": "staging", "container": "bos-v15-memory-1", "tail": 200})` (cut)
13. `get_metrics({"env": "staging"})`
14. `get_gateway({"env": "staging-model"})`
15. `list_sources({})`
