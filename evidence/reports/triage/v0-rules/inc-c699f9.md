# Triage report: inc-c699f9

- **Alert:** `brain_events_stuck` (high) on `brain` in `bos-dev` at 2026-12-16T16:46:00Z
- **Summary:** brain_events_pending > 500 and processed/min == 0 for 15 minutes
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `migration_lock_stuck_consumer` (confidence 0.95)

A schema migration (usually from a recent deploy) holds a database lock; the Brain event consumer blocks on it and the queue backs up.

Evidence:
- `log:postgres:13`: 2026-12-16T16:26:00Z LOG   process 4412 still waiting for ShareLock on transaction 998811 after 1000.2 ms
- `metric:postgres_active_locks`: metric:postgres_active_locks: first=0 last=4 max=4 (locks)
- `deploy:2`: 2026-12-16T16:05:00Z brain v1.8.1->v1.8.2: events table maintenance (migration 0042)
- `alert`: ALERT brain_events_stuck: brain_events_pending > 500 and processed/min == 0 for 15 minutes

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `upstream_quota_exhausted` (confidence 0.50)

The hosted model API (Gemini) is returning 429 quota errors, so Brain calls fail/retry and events stall.

Evidence:
- `log:brain:6`: 2026-12-16T15:40:00Z WARN  gemini call failed 429 RESOURCE_EXHAUSTED (retry 1/8)
- `log:brain:10`: 2026-12-16T16:01:00Z WARN  gemini call failed 429 RESOURCE_EXHAUSTED (retry 1/8)
- `log:brain:13`: 2026-12-16T16:16:00Z WARN  gemini call failed 429 RESOURCE_EXHAUSTED (retry 1/8)

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 3. `mail_oauth_expired` (confidence 0.50)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:10`: 2026-12-16T16:04:28Z INFO  token valid, expires in 38m
- `log:mail-poller:15`: 2026-12-16T16:32:19Z INFO  token valid, expires in 38m
- `log:mail-poller:16`: 2026-12-16T16:37:14Z INFO  token valid, expires in 38m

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

