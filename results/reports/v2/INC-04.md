# INC-04: CertificateExpiringSoon on mission-control (staging)

> TLS certificate for staging.bos.example expires in 6 days; renewal normally happens at 30 days.

**Agent summary:** The TLS certificate for mission-control (staging.bos.example) is expiring in 6 days because ACME HTTP-01 renewal attempts are timing out. Deploy d-290 removed HTTP port 80 ingress from security group sg-bos-staging, preventing Let's Encrypt from reaching the Caddy challenge endpoint. Escalated to restore port 80 ingress access in Terraform/cloud config.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `acme_challenge_blocked`: ACME HTTP-01 certificate renewal for mission-control (staging.bos.example) is failing because port 80 ingress was removed from security group sg-bos-staging, blocking Let's Encrypt challenge requests. | 0.95 | `alert`, `log:mission-control:2`, `log:mission-control:20`, `deploy:d-290`, `metric:http_port80_reachable` | Restoring HTTP port 80 ingress access in security group sg-bos-staging allows ACME HTTP-01 challenge connections to reach mission-control and renew the TLS certificate. | Port 80 HTTP ingress is open and reachable, or ACME renewal fails for reason other than connection timeout on HTTP. |

**Suggested runbook:** `escalate`  — Restoring HTTP port 80 ingress on security group sg-bos-staging requires a network/infrastructure change via Terraform, which must be performed by an engineer.

**Gate:** escalated to a human; no action proposed

**Scored against truth:** true cause `acme_challenge_blocked`, top-1 ✅, top-3 ✅, runbook ✅ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v2/INC-04.jsonl` · 9 tool calls
