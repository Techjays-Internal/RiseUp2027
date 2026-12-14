# Triage: inc-11-stale-alert

**Alert:** BOS v1.5 server: brain events stuck (raised 40 minutes ago)

**Summary:** The alert 'brain events stuck' is stale; brain container is healthy, event queues are empty, and all 10 preflight checks pass.

## Hypotheses

1. **no_fault_found** (confidence 0.95): Nothing is wrong currently; the brain container is healthy, preflight checks pass, and event queues are clear.
   - evidence (get_bos_queues): `"events_by_status": {}`
   - evidence (get_bos_queues): `"seconds_since_brain_last_started_work": null`
   - evidence (get_bos_queues): `"failed_reasons": []`
   - evidence (get_preflight): `PASS  10 of 10 checks green`
   - evidence (get_preflight): `PASS  brain: http://127.0.0.1:5542/health answers`
   - evidence (get_containers): `bos-v15-brain-1 | running | healthy | 0 | 0 | False | 2026-12-16T09:38:26.377803534Z | 2026-12-16T09:37:00.936312338Z`
   - would confirm: get_bos_queues continues to report empty queues and no failed reasons under active workload.
   - would rule out: New events building up in queued or failed state in get_bos_queues or bos-v15-brain-1 failing health checks.

## Impact

- **affected:** none
- **checked healthy:** bos-v15-brain-1, bos-v15-memory-1, bos-v15-postgres-1, bos-v15-salesops-api-1, bos-v15-mission-control-1, bos-v15-fake-model-1, BOS v1.5 preflight suite, Brain event queue
- **changed for another reason:** 2026-12-16T09:08:37Z config: .env BRAIN_MEMORY_BACKEND=postgres-v2 (Memory store migration, step 1), 2026-12-16T09:12:02Z rollback: .env restored, bos-v15-brain-1 restarted at 2026-12-16T09:38:26Z
- **not checked:** staging-model environment (bos-model-gateway-1, bos-model-llm-base-1, bos-model-llm-ft-1)

## Proposed fix

No runbook proposed.

**Escalate:** No runbook action needed as all services are healthy and preflight checks pass. Ask an operator to verify and silence/resolve the stale alert.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (13 tool calls, 24.6 s, 5 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_bos_queues({"env": "staging"})`
6. `get_preflight({"env": "staging"})`
7. `get_logs({"env": "staging", "tail": 100, "container": "bos-v15-brain-1"})`
8. `list_runbooks({})`
9. `get_logs({"container": "bos-v15-brain-1", "env": "staging"})`
10. `get_logs({"env": "staging", "container": "bos-v15-salesops-api-1"})`
11. `get_host({"env": "staging"})`
12. `get_metrics({"env": "staging"})`
13. `list_sources({})`
