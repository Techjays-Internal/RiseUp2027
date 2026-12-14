# Triage: inc-11-stale-alert

**Alert:** BOS v1.5 server: brain events stuck (raised 40 minutes ago)

**Summary:** The alert regarding brain events being stuck in staging is stale. Brain and all staging services are currently running, healthy, and passing all preflight checks with zero queued or failed events.

## Hypotheses

1. **no_fault_found** (confidence 0.95): The alert raised 40 minutes ago was triggered during a service restart and migration around 09:38Z and is now stale; all queues are currently empty and healthy.
   - evidence (get_bos_queues): `"events_by_status": {}`
   - evidence (get_bos_queues): `"seconds_since_brain_last_started_work": null`
   - evidence (get_bos_queues): `"failed_reasons": []`
   - evidence (alarms): `no CloudWatch alarm in ALARM state`
   - evidence (get_preflight): `PASS  10 of 10 checks green`
   - evidence (get_containers): `bos-v15-brain-1 | running | healthy | 0 | 0 | False | 2026-12-16T09:38:26.377803534Z | 2026-12-16T09:37:00.936312338Z`
   - would confirm: Queue polling showing events_by_status remaining empty and preflight checks staying 10/10 green.
   - would rule out: New events becoming stuck in processing status or get_bos_queues reporting non-empty failed_reasons.

## Impact

- **affected:** none
- **checked healthy:** bos-v15-brain-1, bos-v15-memory-1, bos-v15-salesops-api-1, bos-v15-mission-control-1, bos-v15-postgres-1, bos-v15-fake-model-1, staging host CPU, memory, and disk
- **changed for another reason:** bos-v15-memory-migrate-1 exited normally at 2026-12-16T09:38:25Z, /opt/salesops-v15/bos-v1.5/.env restored at 2026-12-16T09:12:02Z
- **not checked:** staging-model environment

## Proposed fix

No runbook proposed.

**Escalate:** No operational action is required as all services and queues are healthy. A engineer should resolve the stale alert in CloudWatch or alert manager if it remains open.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (17 tool calls, 27.2 s, 5 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `list_sources({})`
6. `get_bos_queues({"env": "staging"})`
7. `get_preflight({"env": "staging"})`
8. `get_logs({"env": "staging", "tail": 100, "container": "bos-v15-brain-1"})`
9. `get_host({"env": "staging"})`
10. `list_runbooks({})`
11. `get_metrics({"env": "staging"})`
12. `get_logs({"container": "bos-v15-brain-1", "tail": 200, "env": "staging"})`
13. `get_logs({"env": "staging", "container": "bos-v15-salesops-api-1", "tail": 200})`
14. `get_logs({"tail": 200, "container": "bos-v15-memory-1", "env": "staging"})` (cut)
15. `get_logs({"grep": ".*", "container": "bos-v15-brain-1", "env": "staging", "tail": 200})`
16. `get_logs({"tail": 200, "grep": ".*", "container": "bos-v15-salesops-api-1", "env": "staging"})`
17. `get_logs({"container": "bos-v15-postgres-1", "env": "staging", "tail": 200, "grep": "error|exception|fail|stuck|warn"})`
