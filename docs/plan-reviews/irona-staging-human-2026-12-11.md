# Plan review: irona-staging, 11 December 2026

| Field | Value |
|---|---|
| Run | `20261211T071417Z` (real AWS sandbox account, us-east-1) |
| Plan | create-only, 56 resources; gates: 0 blocking, 18 accepted (risk register), 1 advisory; AI review: low risk, approve with caution |
| Staging differs from dev | 2 replicas (ENV-004), CloudFront HTTPS front door, ALB deletion protection, longer log retention (the review's "How this environment differs from dev" table) |
| Approval | **typed by the engineer in the terminal UI** (`method: tui`, Neville Fernandez, 2026-12-11 07:20:17 UTC = 12:50 PM IST): [approval record](../approvals/irona-staging/20261211T071417Z.json) |
| Engineer's decisions | deploy publicly over HTTPS via CloudFront with dummy settings, destroyed the same day (option A); CKV_AWS_305 (default root object) accepted for this server-origin distribution, owner Neville; health check `/.well-known/oauth-protected-resource` instead of `/` |

## Results
| Step | Result |
|---|---|
| Deploy (typed approval) | applied; ECS 2/2 running; both ALB targets **healthy** |
| HTTPS through CloudFront | `/.well-known/oauth-protected-resource` **200**; `/sign-in` **200**; `/` 500 as expected without a real Supabase project |
| Agent verify | reported FAIL because it checked `/` (the spec still lists `/` as the health path; only the Terraform target group was corrected). Not an outage; the follow-up is to correct the spec's `health_path` too |
| Destroy (typed approval, `20261211T083122Z`, 2:02 PM IST) | destroyed ([record](../approvals/irona-staging/20261211T083122Z.json)) |
