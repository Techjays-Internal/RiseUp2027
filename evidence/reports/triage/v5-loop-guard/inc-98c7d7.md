# Triage report: inc-98c7d7

- **Alert:** `cert_expiring` (medium) on `mission-control` in `bos-dev` at 2026-12-14T08:24:00Z
- **Summary:** TLS certificate for mission-control.bos.example expires in 6 days (auto-renew should have run at 30 days)
- **Agent:** v5-loop-guard / qwen2.5:1.5b (replayed from cassette) | status `ok` | 1 tool calls, 2 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `cert_renewal_failed` (confidence 0.90)

The automatic TLS certificate renewal failed, causing the mission-control.bos.example certificate to expire in 6 days.

Evidence:
- `alert`: ALERT cert_expiring: TLS certificate for mission-control.bos.example expires in 6 days (auto-renew should have run at 30 days)

- **Would confirm:** 
- **Rules out:** The certificate renewal was successful or the mission-control.bos.example service is not affected.

## Proposed fix (NOT executed: needs human approval)

Agent proposed a fix that failed validation and was dropped: param service='mission-control' not in allow-list ['brain', 'salesops', 'model-gateway', 'memory']

## Answer key (evaluation only)

Truth: `cert_renewal_failed`. Top-1 CORRECT.

