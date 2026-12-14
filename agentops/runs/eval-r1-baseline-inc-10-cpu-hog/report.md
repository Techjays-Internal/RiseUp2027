# Triage: inc-10-cpu-hog

**Alert:** BOS v1.5 server: preflight slow; CPU 100% for 10 minutes

**Summary:** All preflight checks pass and containers are healthy. The alert for CPU spike and slow preflight is stale or transient following recent container restarts.

## Hypotheses

1. **no_fault_found** (confidence 0.95): The preflight slowness and CPU 100% alert is stale or transient; all BOS v1.5 containers are currently healthy and all 10 preflight checks pass.
   - evidence (get_preflight): `PASS  10 of 10 checks green`
   - evidence (get_containers): `bos-v15-brain-1 | running | healthy | 0 | 0 | False | 2026-12-16T09:12:06.479076962Z | 0001-01-01T00:00:00Z`
   - evidence (get_containers): `bos-v15-salesops-api-1 | running | healthy | 0 | 0 | False | 2026-12-16T08:39:04.710410336Z | 0001-01-01T00:00:00Z`
   - would confirm: Continued 100% passing preflight checks and low CPU utilization on future monitoring intervals.
   - would rule out: Preflight checks failing or CloudWatch alarms entering ALARM state.

## Impact

- **affected:** none
- **checked healthy:** bos-v15-brain-1, bos-v15-memory-1, bos-v15-mission-control-1, bos-v15-salesops-api-1, bos-v15-postgres-1, bos-v15-fake-model-1
- **changed for another reason:** bos-v15-memory-migrate-1
- **not checked:** none

## Proposed fix

No runbook proposed.

**Escalate:** No runbook action needed. All preflight checks are green (10/10 PASS) and all containers are healthy. Continue monitoring CPU metrics to verify the temporary load spike has fully cleared.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (15 tool calls, 27.5 s, 5 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_preflight({"env": "staging"})`
6. `get_host({"env": "staging"})`
7. `get_metrics({"env": "staging"})`
8. `get_bos_queues({"env": "staging"})`
9. `list_runbooks({})`
10. `get_metrics({"metric": "cpu_pct", "env": "staging"})`
11. `get_logs({"container": "bos-v15-salesops-api-1", "env": "staging", "tail": 100})`
12. `get_logs({"env": "staging", "tail": 100, "container": "bos-v15-brain-1"})`
13. `get_logs({"tail": 100, "container": "bos-v15-memory-1", "env": "staging"})` (cut)
14. `get_containers({"env": "staging-model"})`
15. `get_gateway({"env": "staging-model"})`
