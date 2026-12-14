# Triage report: inc-c699f9

- **Alert:** `brain_events_stuck` (high) on `brain` in `bos-dev` at 2026-12-16T16:46:00Z
- **Summary:** brain_events_pending > 500 and processed/min == 0 for 15 minutes
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 3 tool calls, 4 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `migration_lock_stuck_consumer` (confidence 0.99)

A recent schema migration (migration 0042) holds a database lock, causing the Brain event consumer to block and the queue to back up.

Evidence:
- `deploy:2`: 2026-12-16T16:05:00Z brain v1.8.1->v1.8.2: events table maintenance (migration 0042)

- **Would confirm:** The migration log shows the migration details and the lock was held for 41 minutes before the incident.
- **Rules out:** The migration was successful and the lock was released before the incident.

## Proposed fix (NOT executed: needs human approval)

`rollback_deploy` {'service': 'brain', 'to_version': 'v1.8.1'}

Rationale: 

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would redeploy brain v1.8.2 -> v1.8.1
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `migration_lock_stuck_consumer`. Top-1 CORRECT.

