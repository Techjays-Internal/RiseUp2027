# Triage: inc-10-cpu-hog

**Alert:** BOS v1.5 server: preflight slow; CPU 100% for 10 minutes

**Summary:** The staging host CPU is saturated at 99.3% with a load average of 5.10 on 2 CPUs due to a host process (engines-demo, PID 102800) running outside the BOS Docker Compose stack. All BOS containers and preflight checks remain green.

## Hypotheses

1. **resource_exhausted_by_other_process** (confidence 0.95): A non-BOS process (engines-demo, PID 102800) running on the staging host is consuming CPU capacity, leading to host load saturation and slow preflight execution.
   - evidence (get_metrics): `cpu_pct: min 0.0, max 99.33, last 99.3 at 15:04 (59 points)`
   - evidence (get_host): `"load": [
  "5.10",
  "3.03",
  "1.51"
 ]`
   - evidence (get_host): `"cpus": 2`
   - evidence (get_host): `" 102800 engines-demo     4.8  0.5"`
   - evidence (get_preflight): `PASS  10 of 10 checks green`
   - would confirm: Inspect host CPU utilization via top or pidstat to verify that PID 102800 (engines-demo) or another non-BOS host process is consuming host CPU cores.
   - would rule out: Finding that CPU utilization drops below 20% while engines-demo runs, or that high CPU usage is caused by BOS Docker containers.
2. **no_fault_found** (confidence 0.05): All BOS containers and health checks are fully operational and passing, though high system CPU load is present.
   - evidence (get_preflight): `PASS  10 of 10 checks green`
   - would confirm: System load average drops below capacity (load < 2.0 on 2 CPUs) without intervention.
   - would rule out: Sustained CPU saturation (cpu_pct near 100%) and elevated load average.

## Impact

- **affected:** Host CPU performance and preflight speed on staging (CPU 99.3%, load 5.10 on 2 CPUs).
- **checked healthy:** bos-v15-brain-1, bos-v15-memory-1, bos-v15-mission-control-1, bos-v15-salesops-api-1, bos-v15-postgres-1, bos-v15-fake-model-1, BOS preflight (10 of 10 checks green)
- **changed for another reason:** Config file /opt/salesops-v15/bos-v1.5/.env restored at 2026-12-16T09:12:02Z after temporary memory backend test.
- **not checked:** staging-model environment containers and gateway (alert isolated to staging).

## Proposed fix

No runbook proposed.

**Escalate:** Escalate to a human operator to log into the staging host, investigate PID 102800 (engines-demo) or other non-BOS processes, and terminate or throttle the process using up host CPU.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (15 tool calls, 37.7 s, 5 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_host({"env": "staging"})`
6. `get_preflight({"env": "staging"})`
7. `get_metrics({"env": "staging"})`
8. `get_bos_queues({"env": "staging"})`
9. `list_runbooks({})`
10. `get_logs({"env": "staging", "tail": 50, "container": "bos-v15-brain-1"})`
11. `get_logs({"tail": 50, "container": "bos-v15-salesops-api-1", "env": "staging"})`
12. `get_logs({"tail": 50, "env": "staging", "container": "bos-v15-memory-1"})`
13. `get_logs({"env": "staging", "tail": 50, "container": "bos-v15-postgres-1"})`
14. `get_logs({"container": "bos-v15-mission-control-1", "env": "staging", "tail": 50})`
15. `get_logs({"container": "bos-v15-fake-model-1", "tail": 50, "env": "staging"})`
