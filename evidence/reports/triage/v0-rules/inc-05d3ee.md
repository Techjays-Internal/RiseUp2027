# Triage report: inc-05d3ee

- **Alert:** `mail_not_read` (high) on `mail-poller` in `bos-dev` at 2026-12-18T07:58:00Z
- **Summary:** No new mail ingested for >45 minutes (mail_poller_last_success_age_seconds > 2700)
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `mail_oauth_expired` (confidence 0.95)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:17`: 2026-12-18T07:38:00Z ERROR token refresh failed: invalid_grant (Token has been expired or revoked)
- `log:mail-poller:18`: 2026-12-18T07:43:00Z ERROR token refresh failed: invalid_grant (Token has been expired or revoked)
- `log:mail-poller:19`: 2026-12-18T07:48:00Z ERROR token refresh failed: invalid_grant (Token has been expired or revoked)
- `metric:mail_poller_last_success_age_seconds`: metric:mail_poller_last_success_age_seconds: first=3 last=3330.0 max=3330.0 (seconds)
- `alert`: ALERT mail_not_read: No new mail ingested for >45 minutes (mail_poller_last_success_age_seconds > 2700)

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

Truth: `mail_oauth_expired`. Top-1 CORRECT.

