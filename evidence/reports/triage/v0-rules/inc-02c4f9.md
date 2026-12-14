# Triage report: inc-02c4f9

- **Alert:** `high_latency` (medium) on `model-gateway` in `bos-dev` at 2026-12-15T19:19:00Z
- **Summary:** p95 latency > 3s for 10 minutes
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `mail_oauth_expired` (confidence 0.50)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:16`: 2026-12-15T19:03:38Z INFO  token valid, expires in 38m
- `log:mail-poller:17`: 2026-12-15T19:04:43Z INFO  token valid, expires in 38m
- `log:mail-poller:20`: 2026-12-15T19:13:11Z INFO  token valid, expires in 38m

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

`refresh_oauth_token` {'service': 'mail-poller'}

Rationale: top hypothesis mail_oauth_expired

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would fetch a new token for mail-poller and restart polling
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `insufficient_evidence`. Top-1 WRONG.

