# Plan review: llm-gateway-demo (dev), 11 December 2026 — engineer's own notes

| Field | Value |
|---|---|
| Run | `20261211T060913Z` (real AWS sandbox account, us-east-1) |
| Plan | create-only, 71 resources; gates: 0 blocking, 15 accepted (risk register), 0 advisory |
| AI review | risk low, recommendation approve; 2 low concerns (shared `services` security group egress; plain-HTTP listener carrying the gateway master key) |
| Approval | **typed by the engineer in the terminal UI** (`method: tui`, approver Neville Fernandez, 2026-12-11 06:22:48 UTC = 11:52 AM IST), bound to the plan fingerprint: [approval record](../approvals/llm-gateway-demo/20261211T060913Z.json) |

## Engineer's review notes (written by Neville, verbatim; the operator IP is redacted)

**What I checked:** The plan is create-only, 71 resources in dev, with no updates or deletes. Only the ALB is public, and its listener allows only my /32 IP (redacted). The gateway and model each have their own security group, and the model accepts traffic on 8080 only from the gateway. The gateway's task role can only call bedrock:InvokeModel and InvokeModelWithResponseStream on the three named model ARNs. Estimated cost is about $4.62/day, or $140/month, mostly Fargate, NAT and the ALB (the 11 alarms and the dashboard aren't priced).

**What looked right:** There are no blocking findings, and gitleaks and app-secrets passed. Both keys are generated into Secrets Manager under a customer-managed KMS key. The model is private and reachable only through Cloud Map, and it requires an API key. Both containers run as non-root with read-only root filesystems.

**AI change I rejected or corrected:** The ALB has deletion_protection = true, but the risk register justifies plain HTTP partly because "the stack is destroyed after the test". With protection on, destroy will fail and the stack will keep running and costing money. I'd set it to false for this dev stack, or add disabling protection as a teardown step.

**Risk I accepted, and why:** I'm accepting a plain-HTTP listener with no access logs for a short dev demo. It's limited to my IP, and every request needs the master key. I know the master key is LiteLLM's admin key and travels unencrypted, so this is dev-only, and production needs HTTPS, a WAF and access logs. I'm also accepting outbound 443 to the internet for Bedrock, ECR and logs.

**Decision:** Approved at 11:52 AM IST by typing yes.

## Follow-up on the engineer's correction (checked by the agent, 11 Dec)

`infra-pilot destroy` already turns deletion protection off on the app's load balancers and RDS before
`terraform destroy` (`internal/pipeline/teardown.go:37`, `disableDeletionProtection`), so a destroy through
the agent does not fail. A plain `terraform destroy` would fail, as the engineer says. **The engineer's second option is the one
applied** ("or add disabling protection as a teardown step"): it is a teardown step in the agent, and it was
verified live four times on 11 Dec (this stack's destroy 71/71, Irona, Irona staging, and BOS staging, where
the same step also lifts EC2 termination protection). Protection stays on in the Terraform because policy
CKV_AWS_150 requires it; a hand-run `terraform destroy` must first turn it off, which the review states. The destroy of this
run is the check; its result is recorded below.

| Step | Result |
|---|---|
| Deploy (typed approval) | applied 71/71; verify 4/4 healthy (gateway and model running, `/health/liveliness` OK) at 12:02 PM IST |
| Quality canary through the live gateway | **PASS**: 50 items, macro F1 0.918, 0 errors, drift −0.021 vs baseline ([canary-20261211-human.json](../../llmops/results/canary-20261211-human.json)) |
| Load test (240 requests) | 0 errors; model 0.84 → 2.4 req/s at 1 → 4 parallel; Nova Micro 1.21 → 4.74 ([live-benchmark-human-20261211.md](../../llmops/results/live-benchmark-human-20261211.md)) |
| Dashboard | all 13 panels exported live and unedited ([dashboard-live-20261211/](../../llmops/results/dashboard-live-20261211/README.md)) |
| Destroy (typed approval, run `20261211T064117Z`) | 71/71 destroyed at 12:17 PM IST; the load balancer's deletion protection was turned off by the agent first, so the engineer's concern did not block teardown; sweep: 0 clusters, 0 load balancers, 0 NAT gateways (KMS keys scheduled for deletion) |
