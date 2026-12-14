# Triage report: inc-2f11d0

- **Alert:** `brain_events_stuck` (high) on `brain` in `bos-dev` at 2026-12-17T17:40:00Z
- **Summary:** brain_events_pending growing; processed/min < 10 for 15 minutes
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 3 tool calls, 4 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `bad_deploy_missing_config` (confidence 0.90)

A recent deploy shipped an image that needs a config/env value that is not set; the service crash-loops or returns 5xx

Evidence:
- `deploy:2`: 2026-12-17T16:45:00Z memory v0.9.1->v0.9.2: fix typo in compaction log

- **Would confirm:** Check if the service is crashing or returning 5xx errors.
- **Rules out:** 

## Proposed fix (NOT executed: needs human approval)

`rollback_deploy` {'service': 'memory', 'to_version': 'v0.9.1'}

Rationale: 

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would redeploy memory v0.9.2 -> v0.9.1
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `upstream_quota_exhausted`. Top-1 WRONG.

