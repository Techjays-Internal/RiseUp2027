# Triage: inc-04-disk-runaway-log

**Alert:** BOS v1.5 server: disk 88% used

**Summary:** The staging host disk is 88% full (28.3 GB used out of 32.1 GB), driven primarily by 18 GB of accumulated log files in /var/log, likely accelerated by recent debug logging on salesops.

## Hypotheses

1. **disk_full** (confidence 0.95): Host disk space on staging reached 88% utilization due to 18 GB of log files accumulating in /var/log.
   - evidence (get_host): `"used_pct": 88.0`
   - evidence (get_host): `"18G	/var/log"`
   - evidence (get_changes): `2026-12-16T10:38:01Z config: LOG_LEVEL=debug enabled for salesops (temporary, for a support ticket)`
   - would confirm: Listing /var/log identifies a single runaway .log file taking up the majority of the 18 GB.
   - would rule out: Disk usage drops below 88% without removing or truncating log files under /var/log.

## Impact

- **affected:** host disk space on staging (88% used, 28.3 GB / 32.1 GB)
- **checked healthy:** bos-v15-brain-1, bos-v15-memory-1, bos-v15-mission-control-1, bos-v15-salesops-api-1, bos-v15-postgres-1, bos-v15-fake-model-1, all 10 preflight checks
- **changed for another reason:** salesops-api LOG_LEVEL set to debug at 2026-12-16T10:38:01Z for a support ticket
- **not checked:** exact individual file names and sizes within /var/log

## Proposed fix

No runbook proposed.

**Escalate:** Inspect /var/log to identify the exact runaway log file name, then execute remove_runaway_log with the specific file path, and revert LOG_LEVEL to info once debugging completes.

## Checks

- hypothesis 1: quote not found in any tool output: '"18G\t/var/log"'

## Trace (8 tool calls, 23.2 s, 5 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_host({"env": "staging"})`
6. `list_runbooks({})`
7. `get_preflight({"env": "staging"})`
8. `get_logs({"container": "bos-v15-salesops-api-1", "env": "staging", "tail": 20})`
