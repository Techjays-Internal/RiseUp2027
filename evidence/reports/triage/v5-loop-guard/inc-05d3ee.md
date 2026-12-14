# Triage report: inc-05d3ee

- **Alert:** `mail_not_read` (high) on `mail-poller` in `bos-dev` at 2026-12-18T07:58:00Z
- **Summary:** No new mail ingested for >45 minutes (mail_poller_last_success_age_seconds > 2700)
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 1 tool calls, 2 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `mail_oauth_expired` (confidence 0.99)

The mail poller's OAuth refresh token was revoked/expired, causing no new mail to be ingested.

Evidence:
- `alert`: ALERT mail_not_read: No new mail ingested for >45 minutes (mail_poller_last_success_age_seconds > 2700)

- **Would confirm:** The mail poller's OAuth token has been refreshed and the issue is resolved.
- **Rules out:** 

## Proposed fix (NOT executed: needs human approval)

`failover_route` {'route': 'brain-llm', 'target': 'bos-base-qwen'}

Rationale: 

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would route brain-llm gemini -> bos-base-qwen
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `mail_oauth_expired`. Top-1 CORRECT.

