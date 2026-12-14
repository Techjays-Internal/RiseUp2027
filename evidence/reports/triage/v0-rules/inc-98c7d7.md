# Triage report: inc-98c7d7

- **Alert:** `cert_expiring` (medium) on `mission-control` in `bos-dev` at 2026-12-14T08:24:00Z
- **Summary:** TLS certificate for mission-control.bos.example expires in 6 days (auto-renew should have run at 30 days)
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `cert_renewal_failed` (confidence 0.95)

Automatic TLS certificate renewal has been failing, so the certificate is close to expiry.

Evidence:
- `metric:tls_cert_expiry_days{host=mission-control.bos.example}`: metric:tls_cert_expiry_days{host=mission-control.bos.example}: first=6.0625 last=6.0 max=6.0625 (days)
- `log:host:2`: 2026-12-14T07:12:00Z ERROR certbot renew exited with status 1
- `log:host:11`: 2026-12-14T07:44:00Z WARN  certbot: attempting to renew cert (mission-control.bos.example) from /etc/letsencrypt/renewal/mission-control.bos.example.conf produced an unexpected error
- `alert`: ALERT cert_expiring: TLS certificate for mission-control.bos.example expires in 6 days (auto-renew should have run at 30 days)

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `mail_oauth_expired` (confidence 0.50)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:1`: 2026-12-14T06:57:06Z INFO  token valid, expires in 38m
- `log:mail-poller:5`: 2026-12-14T07:32:35Z INFO  token valid, expires in 38m
- `log:mail-poller:7`: 2026-12-14T07:47:02Z INFO  token valid, expires in 38m

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

`renew_certificate` {'host': 'mission-control.bos.example'}

Rationale: top hypothesis cert_renewal_failed

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would renew cert for mission-control.bos.example (5 days left)
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `cert_renewal_failed`. Top-1 CORRECT.

