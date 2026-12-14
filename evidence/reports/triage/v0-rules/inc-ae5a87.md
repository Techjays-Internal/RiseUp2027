# Triage report: inc-ae5a87

- **Alert:** `brain_events_stuck` (high) on `brain` in `bos-dev` at 2026-12-18T18:24:00Z
- **Summary:** brain_events_pending > 500 and processed/min == 0 for 15 minutes
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `migration_lock_stuck_consumer` (confidence 0.60)

A schema migration (usually from a recent deploy) holds a database lock; the Brain event consumer blocks on it and the queue backs up.

Evidence:
- `metric:postgres_active_locks`: metric:postgres_active_locks: first=0 last=3 max=4 (locks)
- `deploy:2`: 2026-12-18T17:43:00Z brain v1.8.1->v1.8.2: events table maintenance (migration 0042)
- `alert`: ALERT brain_events_stuck: brain_events_pending > 500 and processed/min == 0 for 15 minutes

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `bad_deploy_missing_config` (confidence 0.30)

A recent deploy shipped an image that needs a config/env value that is not set; the service crash-loops or returns 5xx.

Evidence:
- `deploy:2`: 2026-12-18T17:43:00Z brain v1.8.1->v1.8.2: events table maintenance (migration 0042)

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

`restart_service` {'service': 'brain-worker'}

Rationale: top hypothesis migration_lock_stuck_consumer

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would restart brain-worker (currently running=True)
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `migration_lock_stuck_consumer`. Top-1 CORRECT.

