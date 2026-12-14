# Triage report: inc-2b29f1

- **Alert:** `high_error_rate` (high) on `salesops` in `bos-dev` at 2026-12-14T13:10:00Z
- **Summary:** salesops 5xx rate > 50% for 10 minutes
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 3 tool calls, 4 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `bad_deploy_missing_config` (confidence 0.90)

The recent deploy added a new service lookup to the lead page, but forgot to set the required config/env value for the salesops service.

Evidence:
- `deploy:2`: 2026-12-14T12:44:00Z salesops v2.3.4->v2.4.0: add memory-service lookup to lead page

- **Would confirm:** Check the config/env for the salesops service to ensure the required value is set.
- **Rules out:** 

## Proposed fix (NOT executed: needs human approval)

`rollback_deploy` {'service': 'salesops', 'to_version': 'v2.3.4'}

Rationale: 

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would redeploy salesops v2.4.0 -> v2.3.4
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `bad_deploy_missing_config`. Top-1 CORRECT.

