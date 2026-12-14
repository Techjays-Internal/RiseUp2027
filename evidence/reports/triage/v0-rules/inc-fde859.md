# Triage report: inc-fde859

- **Alert:** `high_error_rate` (high) on `salesops` in `bos-dev` at 2026-12-14T22:29:00Z
- **Summary:** salesops 5xx rate > 50% for 10 minutes
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `bad_deploy_missing_config` (confidence 0.95)

A recent deploy shipped an image that needs a config/env value that is not set; the service crash-loops or returns 5xx.

Evidence:
- `metric:container_restarts_total{service=salesops}`: metric:container_restarts_total{service=salesops}: first=0 last=16 max=16 (count)
- `deploy:2`: 2026-12-14T22:03:00Z salesops v2.3.4->v2.4.0: refactor settings loader
- `log:salesops:15`: 2026-12-14T22:12:00Z ERROR startup failed: configuration error
- `log:salesops:18`: 2026-12-14T22:16:00Z ERROR startup failed: configuration error
- `log:salesops:20`: 2026-12-14T22:20:00Z ERROR startup failed: configuration error

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `mail_oauth_expired` (confidence 0.50)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:10`: 2026-12-14T21:31:38Z INFO  token valid, expires in 38m
- `log:mail-poller:14`: 2026-12-14T21:49:25Z INFO  token valid, expires in 38m
- `log:mail-poller:15`: 2026-12-14T21:55:39Z INFO  token valid, expires in 38m

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

`rollback_deploy` {'service': 'salesops', 'to_version': 'v2.3.4'}

Rationale: top hypothesis bad_deploy_missing_config

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would redeploy salesops v2.4.0 -> v2.3.4
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `bad_deploy_missing_config`. Top-1 CORRECT.

