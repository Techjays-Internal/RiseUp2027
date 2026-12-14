# Triage: inc-10-cpu-hog

**Alert:** BOS v1.5 server: preflight slow; CPU 100% for 10 minutes

**Summary:** Host CPU on staging is saturated at ~99.3% with a load average of 5.10 on 2 CPUs due to an unmanaged non-BOS process (engines-demo, PID 102800). All BOS v1.5 containers remain healthy and 10 of 10 preflight checks pass.

## Hypotheses

1. **resource_exhausted_by_other_process** (confidence 0.92): An unmanaged host process engines-demo (PID 102800) is consuming CPU resources on the staging host, causing system CPU usage to hit 99.3% and slowing system execution.
   - evidence (get_metrics): `cpu_pct: min 0.0, max 99.33, last 99.3 at 15:04 (59 points)`
   - evidence (get_host): `"cpus": 2`
   - evidence (get_host): `"5.10"`
   - evidence (get_host): ` 102800 engines-demo     4.8  0.5`
   - evidence (get_containers): `bos-v15-brain-1 | running | healthy | 0 | 0 | False | 2026-12-16T09:12:06.479076962Z | 0001-01-01T00:00:00Z`
   - evidence (get_preflight): `PASS  10 of 10 checks green`
   - would confirm: Checking host CPU per-process usage directly on the staging host and verifying that PID 102800 (engines-demo) is pinning CPU cores, then terminating it to verify CPU load drops.
   - would rule out: Finding that engines-demo has stopped running while total host CPU consumption remains saturated at ~99%.
2. **no_fault_found** (confidence 0.08): BOS v1.5 containers on staging are healthy and preflight checks pass.
   - evidence (get_preflight): `PASS  10 of 10 checks green`
   - would confirm: Host CPU metric drops back down to normal baseline without intervention while preflight checks remain green.
   - would rule out: Host CPU metric remains saturated at 99.3% with system load exceeding total core count.

## Impact

- **affected:** staging host CPU performance (saturated at 99.3% with high system load)
- **checked healthy:** bos-v15-brain-1, bos-v15-memory-1, bos-v15-mission-control-1, bos-v15-salesops-api-1, bos-v15-postgres-1, bos-v15-fake-model-1, staging preflight (10 of 10 green)
- **changed for another reason:** .env configuration restored at 2026-12-16T09:12:02Z, salesops LOG_LEVEL changed back to info at 2026-12-16T09:08:03Z
- **not checked:** staging-model environment

## Proposed fix

No runbook proposed.

**Escalate:** Escalate to host system administrators to inspect process PID 102800 (engines-demo) on the staging host, determine why a non-BOS process is executing, and terminate or throttle it to recover host CPU capacity.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (12 tool calls, 34.6 s, 4 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_host({"env": "staging"})`
6. `get_preflight({"env": "staging"})`
7. `get_metrics({"env": "staging"})`
8. `get_bos_queues({"env": "staging"})`
9. `list_runbooks({})`
10. `get_logs({"tail": 50, "container": "bos-v15-brain-1", "env": "staging"})`
11. `get_logs({"tail": 50, "env": "staging", "container": "bos-v15-salesops-api-1"})`
12. `get_logs({"env": "staging", "container": "bos-v15-postgres-1", "tail": 50})`
