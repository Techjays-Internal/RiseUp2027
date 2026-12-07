# Plan review: irona (dev), 11 December 2026 — engineer's review notes

| Field | Value |
|---|---|
| Run | `20261211T064526Z` (real AWS sandbox account, us-east-1) |
| Plan | create-only, 48 resources; gates: 0 blocking, 11 accepted (risk register), 0 advisory |
| Verdict | GO WITH CONDITIONS (accepted risks; AI review: low risk, approve with caution) |
| Target decision | current platform Vercel + Supabase (`vercel.json`, `supabase/`, `trigger.config.ts`) → AWS ECS Fargate ARM64 behind an ALB; App Runner closed to new customers, Amplify Hosting needs a Git connection, Lambda/OpenNext risky for Next.js 16 streaming routes |
| Approval | **typed by the engineer in the terminal UI** (`method: tui`, Neville Fernandez, 2026-12-11 06:57:37 UTC = 12:27 PM IST), bound to the plan fingerprint: [approval record](../approvals/irona/20261211T064526Z.json) |

## Engineer's review notes
Drafted with the agent from this run's plan, gates and review, then read, accepted and adopted by Neville (11 Dec).

**What I checked:** The plan is create-only, 48 resources in dev. Following "keep the platform it uses today", Irona (Vercel today) goes to ECS Fargate ARM64 behind a load balancer. App Runner is closed to new AWS customers, and Amplify needs a Git connection we can't give internal code. Supabase stays external with dummy settings, and Trigger.dev is off.

**What looked right:** 0 blocking findings, and the AI rated it low risk. The one secret (DATA_KEK) is generated into Secrets Manager under our KMS key, and the app runs in private subnets.

**AI change I rejected or corrected:** The AI opened the load balancer to 0.0.0.0/0, and I restricted it to my IP only. It also added an access-log bucket with KMS encryption, which AWS can't deliver load balancer logs to, so I removed it. Its health check used `/`, which needs a real Supabase. I changed it to `/.well-known/oauth-protected-resource`, which returns static JSON. That also settles the AI review's own health-check concern.

**Risk I accepted, and why:** Plain HTTP without access logs, for a short dev test limited to my IP with dummy data, destroyed today. Production needs HTTPS, a WAF and real Supabase settings.

**Decision:** Approved at 12:27 PM IST by typing yes.

## Results
| Step | Result |
|---|---|
| Deploy (typed approval) | applied 48/48; ECS 1/1 running, steady state; ALB target **healthy** (12:34 PM IST) |
| HTTP through the ALB (operator IP only) | `/.well-known/oauth-protected-resource` **200**; `/sign-in` **200**; `/` 500 as expected without a real Supabase project (dummy settings, recorded in the plan notes) |
| Destroy (typed approval, `20261211T072546Z`, 1:10 PM IST) | **48/48 destroyed**; image registry deleted ([record](../approvals/irona/20261211T072546Z.json)) |
