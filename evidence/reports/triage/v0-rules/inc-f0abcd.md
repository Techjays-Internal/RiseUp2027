# Triage report: inc-f0abcd

- **Alert:** `brain_events_stuck` (high) on `brain` in `bos-dev` at 2026-12-15T07:05:00Z
- **Summary:** brain_events_pending growing; processed/min < 10 for 15 minutes
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `upstream_quota_exhausted` (confidence 0.60)

The hosted model API (Gemini) is returning 429 quota errors, so Brain calls fail/retry and events stall.

Evidence:
- `metric:gemini_429_per_min`: metric:gemini_429_per_min: first=0 last=55.0 max=55.0 (req/min)
- `log:brain:21`: 2026-12-15T06:57:12Z WARN  upstream=gemini retry 1/8 backoff=2s
- `log:brain:22`: 2026-12-15T07:00:36Z WARN  upstream=gemini retry 2/8 backoff=4s

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `migration_lock_stuck_consumer` (confidence 0.30)

A schema migration (usually from a recent deploy) holds a database lock; the Brain event consumer blocks on it and the queue backs up.

Evidence:
- `deploy:3`: 2026-12-15T05:52:00Z brain v1.8.1->v1.8.2: add index on events(account_id) [migration 0042]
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

