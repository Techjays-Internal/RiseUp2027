# Triage report: inc-2f11d0

- **Alert:** `brain_events_stuck` (high) on `brain` in `bos-dev` at 2026-12-17T17:40:00Z
- **Summary:** brain_events_pending growing; processed/min < 10 for 15 minutes
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `upstream_quota_exhausted` (confidence 0.95)

The hosted model API (Gemini) is returning 429 quota errors, so Brain calls fail/retry and events stall.

Evidence:
- `log:brain:16`: 2026-12-17T17:20:00Z ERROR upstream gemini returned 429 (retry backoff 64s)
- `log:brain:18`: 2026-12-17T17:25:00Z ERROR upstream gemini returned 429 (retry backoff 64s)
- `log:brain:22`: 2026-12-17T17:30:00Z ERROR upstream gemini returned 429 (retry backoff 64s)
- `metric:gemini_429_per_min`: metric:gemini_429_per_min: first=0 last=55.0 max=55.0 (req/min)
- `log:brain:23`: 2026-12-17T17:30:00Z WARN  event retry scheduled backoff=64s
- `log:brain:25`: 2026-12-17T17:34:00Z WARN  event retry scheduled backoff=64s

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `mail_oauth_expired` (confidence 0.50)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:10`: 2026-12-17T17:12:45Z INFO  token valid, expires in 38m
- `log:mail-poller:13`: 2026-12-17T17:21:54Z INFO  token valid, expires in 38m
- `log:mail-poller:15`: 2026-12-17T17:32:11Z INFO  token valid, expires in 38m

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 3. `migration_lock_stuck_consumer` (confidence 0.10)

A schema migration (usually from a recent deploy) holds a database lock; the Brain event consumer blocks on it and the queue backs up.

Evidence:
- `alert`: ALERT brain_events_stuck: brain_events_pending growing; processed/min < 10 for 15 minutes

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

`failover_route` {'route': 'brain-llm', 'target': 'bos-base-qwen'}

Rationale: top hypothesis upstream_quota_exhausted

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would route brain-llm gemini -> bos-base-qwen
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `upstream_quota_exhausted`. Top-1 CORRECT.

