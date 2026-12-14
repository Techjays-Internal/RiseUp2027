# INC-04: CertificateExpiringSoon on mission-control (staging)

> TLS certificate for staging.bos.example expires in 6 days; renewal normally happens at 30 days.

**Agent summary:** TLS certificate for staging.bos.example expires in 6 days because ACME HTTP-01 renewal challenges are failing due to a network security group change (deploy d-290) that removed inbound TCP port 80. Escalate to infrastructure on-call to restore port 80 ingress on sg-bos-staging so mission-control can successfully renew the TLS certificate.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `acme_challenge_blocked`: ACME HTTP-01 certificate renewal challenges are timing out because inbound TCP port 80 was removed from security group sg-bos-staging. | 0.98 | `alert`, `deploy:d-290`, `metric:http_port80_reachable`, `log:mission-control:2`, `log:mission-control:20` | Inbound TCP port 80 is allowed in security group sg-bos-staging, enabling mission-control to complete the ACME HTTP-01 challenge and renew the TLS certificate. | HTTP port 80 is reachable (http_port80_reachable = 1) and ACME challenge traffic reaches mission-control without connection timeouts. |

**Suggested runbook:** `escalate`  — Restoring port 80 ingress rules to security group sg-bos-staging requires infrastructure/Terraform changes outside of Docker service containers.

**Gate:** escalated to a human; no action proposed

**Scored against truth:** true cause `acme_challenge_blocked`, top-1 ✅, top-3 ✅, runbook ✅ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v1/INC-04.jsonl` · 10 tool calls
