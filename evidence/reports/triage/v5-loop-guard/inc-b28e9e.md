# Triage report: inc-b28e9e

- **Alert:** `disk_filling` (medium) on `host` in `bos-dev` at 2026-12-14T13:54:00Z
- **Summary:** /var/lib/docker at 91% and projected full in ~3h
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 3 tool calls, 4 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `bad_deploy_missing_config` (confidence 0.90)

A recent deploy shipped an image that needs a config/env value that is not set; the service crash-loops or returns 5xx

Evidence:
- `deploy:2`: 2026-12-14T12:38:00Z brain v1.8.2->v1.8.3: config refresh

- **Would confirm:** Check if the config/env value is set in the deployed image.
- **Rules out:** 

## Proposed fix (NOT executed: needs human approval)

`rollback_deploy` {'service': 'brain', 'to_version': 'v1.8.2'}

Rationale: 

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would redeploy brain v1.8.3 -> v1.8.2
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `debug_log_flood`. Top-1 WRONG.

