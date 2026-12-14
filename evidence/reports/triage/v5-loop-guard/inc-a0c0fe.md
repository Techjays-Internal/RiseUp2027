# Triage report: inc-a0c0fe

- **Alert:** `high_latency` (medium) on `host` in `bos-dev` at 2026-12-18T11:20:00Z
- **Summary:** p95 latency across services > 3s for 10 minutes
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 3 tool calls, 4 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `bad_deploy_missing_config` (confidence 0.90)

A recent deploy shipped an image that needs a config/env value that is not set; the service crash-loops or returns 5xx

Evidence:
- `deploy:2`: 2026-12-18T10:50:00Z salesops v2.3.4->v2.3.5: add leads export CSV endpoint

- **Would confirm:** The service is crashing or returning 5xx errors.
- **Rules out:** 

## Proposed fix (NOT executed: needs human approval)

`rollback_deploy` {'service': 'salesops', 'to_version': 'v2.3.4'}

Rationale: 

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would redeploy salesops v2.3.5 -> v2.3.4
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `nightly_snapshot_io`. Top-1 WRONG.

