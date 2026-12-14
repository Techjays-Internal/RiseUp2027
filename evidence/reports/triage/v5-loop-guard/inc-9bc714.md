# Triage report: inc-9bc714

- **Alert:** `cert_expiring` (medium) on `mission-control` in `bos-dev` at 2026-12-16T07:48:00Z
- **Summary:** TLS certificate for mission-control.bos.example expires in 9 days (auto-renew should have run at 30 days)
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 3 tool calls, 4 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `cert_renewal_failed` (confidence 0.90)

The automatic TLS certificate renewal has failed, causing the mission-control.bos.example TLS certificate to be close to expiry.

Evidence:
- `alert`: ALERT cert_expiring: TLS certificate for mission-control.bos.example expires in 9 days (auto-renew should have run at 30 days)

- **Would confirm:** 
- **Rules out:** The certificate is not close to expiry.

## Proposed fix (NOT executed: needs human approval)

Agent proposed a fix that failed validation and was dropped: param service='mission-control' not in allow-list ['brain', 'salesops', 'model-gateway', 'memory']

## Answer key (evaluation only)

Truth: `cert_renewal_failed`. Top-1 CORRECT.

