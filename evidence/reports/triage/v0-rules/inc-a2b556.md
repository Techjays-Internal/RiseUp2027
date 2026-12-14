# Triage report: inc-a2b556

- **Alert:** `brain_events_stuck` (high) on `brain` in `bos-dev` at 2026-12-17T21:30:00Z
- **Summary:** brain_events_pending > 500 and processed/min == 0 for 15 minutes
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `migration_lock_stuck_consumer` (confidence 0.95)

A schema migration (usually from a recent deploy) holds a database lock; the Brain event consumer blocks on it and the queue backs up.

Evidence:
- `log:brain:19`: 2026-12-17T21:12:00Z ERROR consumer blocked: lock_timeout waiting for relation "events"
- `log:brain:20`: 2026-12-17T21:16:00Z ERROR consumer blocked: lock_timeout waiting for relation "events"
- `log:brain:21`: 2026-12-17T21:20:00Z ERROR consumer blocked: lock_timeout waiting for relation "events"
- `metric:postgres_active_locks`: metric:postgres_active_locks: first=0 last=3 max=4 (locks)
- `deploy:2`: 2026-12-17T20:49:00Z brain v1.8.1->v1.8.2: add index on events(account_id) [migration 0042]
- `alert`: ALERT brain_events_stuck: brain_events_pending > 500 and processed/min == 0 for 15 minutes

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `mail_oauth_expired` (confidence 0.50)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:11`: 2026-12-17T20:51:24Z INFO  token valid, expires in 38m
- `log:mail-poller:12`: 2026-12-17T20:52:30Z INFO  token valid, expires in 38m
- `log:mail-poller:18`: 2026-12-17T21:25:50Z INFO  token valid, expires in 38m

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 3. `bad_deploy_missing_config` (confidence 0.30)

A recent deploy shipped an image that needs a config/env value that is not set; the service crash-loops or returns 5xx.

Evidence:
- `deploy:2`: 2026-12-17T20:49:00Z brain v1.8.1->v1.8.2: add index on events(account_id) [migration 0042]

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

