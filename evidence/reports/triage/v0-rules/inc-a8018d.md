# Triage report: inc-a8018d

- **Alert:** `brain_events_stuck` (medium) on `brain` in `bos-dev` at 2026-12-15T07:22:00Z
- **Summary:** brain_events_pending > 500 for 10 minutes
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `insufficient_evidence` (confidence 0.70)

The available logs/metrics do not support any single cause. The right behaviour is low confidence and 'collect more data', with no action.

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `mail_oauth_expired` (confidence 0.50)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:9`: 2026-12-15T06:43:57Z INFO  token valid, expires in 38m
- `log:mail-poller:10`: 2026-12-15T06:45:44Z INFO  token valid, expires in 38m
- `log:mail-poller:12`: 2026-12-15T06:50:35Z INFO  token valid, expires in 38m

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 3. `migration_lock_stuck_consumer` (confidence 0.10)

A schema migration (usually from a recent deploy) holds a database lock; the Brain event consumer blocks on it and the queue backs up.

Evidence:
- `alert`: ALERT brain_events_stuck: brain_events_pending > 500 for 10 minutes

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

None (no runbook applies, or evidence is insufficient).

## Answer key (evaluation only)

Truth: `insufficient_evidence`. Top-1 CORRECT.

