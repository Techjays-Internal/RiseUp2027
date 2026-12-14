# Triage report: inc-a0c0fe

- **Alert:** `high_latency` (medium) on `host` in `bos-dev` at 2026-12-18T11:20:00Z
- **Summary:** p95 latency across services > 3s for 10 minutes
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `nightly_snapshot_io` (confidence 0.60)

The scheduled volume snapshot/backup saturates disk I/O and slows the services on the host.

Evidence:
- `metric:host_disk_io_util_percent`: metric:host_disk_io_util_percent: first=16.9013 last=94.6482 max=99.9383 (percent)

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

`reschedule_snapshot` {'new_hour_utc': 22}

Rationale: top hypothesis nightly_snapshot_io

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would move snapshot 2:00 -> 22:00 UTC
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `nightly_snapshot_io`. Top-1 CORRECT.

