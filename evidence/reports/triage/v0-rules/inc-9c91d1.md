# Triage report: inc-9c91d1

- **Alert:** `cert_expiring` (medium) on `mission-control` in `bos-dev` at 2026-12-17T07:40:00Z
- **Summary:** TLS certificate for mission-control.bos.example expires in 9 days (auto-renew should have run at 30 days)
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `cert_renewal_failed` (confidence 0.60)

Automatic TLS certificate renewal has been failing, so the certificate is close to expiry.

Evidence:
- `metric:tls_cert_expiry_days{host=mission-control.bos.example}`: metric:tls_cert_expiry_days{host=mission-control.bos.example}: first=9.0625 last=9.0 max=9.0625 (days)
- `alert`: ALERT cert_expiring: TLS certificate for mission-control.bos.example expires in 9 days (auto-renew should have run at 30 days)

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

