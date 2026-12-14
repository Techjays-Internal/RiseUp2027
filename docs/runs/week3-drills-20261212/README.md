# Week 3 live incident drills, 12 Dec 2026: DELEGATED test runs (not human-approved)

Stack `llm-gateway-demo` (dev), AWS sandbox account `<account-id>`, us-east-1. Every approval in this
folder is `method: delegated` under the owner's scoped grant. None is a human approval. The owner's
own typed `yes` is required for the final runs (see "What the owner's final runs must cover").

| Item | Value |
|---|---|
| Grant (run 1, 12:52 AM to 01:26 AM) | `week3-live-drills-2026-12-12`: apps [llm-gateway-demo], env [dev], actions [apply, destroy, runbook, fault], delegator "owner", granted 2026-12-11T19:20Z, expires 2026-12-12T03:20Z |
| Grant (run 2, 09:11 PM to 10:15 PM) | `week3-live-drills-2026-12-12-r2`: same scope, granted 2026-12-12T15:40Z, expires 2026-12-12T21:40Z (6 h) |
| Reason (both) | "Week 3 live test drills, delegated 12 Dec 2026; final runs need his typed approval" |
| Where the grant lived | an uncommitted local copy of `infra-pilot.aws.yaml` (profile `default`), never committed |
| Code | branch `w3-drills` (main 27e9055 + the fixes below) |

All times are IST, 12-hour. The run paused for about 20 hours (Claude usage limit at 01:30 AM, then the AWS
session expired). The stack stayed up during the pause with the model scaled to 0. Full timeline: [timeline.txt](timeline.txt).

## Summary

| Drill | Started by | Triage result | Runbook / action | Approval | Re-verify / alarm | MTTR |
|---|---|---|---|---|---|---|
| A. Deploy | `infra-pilot deploy` | n/a | 76 resources, gates 0 blocking | delegated | 4/4 healthy. `watch` registers 12 alarms incl. `gateway-response-time-p95` and `gateway-bedrock-spend` (`alarm-state.json`) | deploy 30m03s |
| 1a. Model down (run 1) | **alarm** `model-no-running-tasks` → `watch` (01:34 AM) | AI call failed (HTTP 429 usage limit) → **escalated, nothing changed** | none | none | n/a (fail-safe) | n/a |
| 1b. Model down (run 2) | `triage --alarm model-no-running-tasks` (alarm still firing; watch had been stopped) | `ecs-scale-service model 0→1`, confidence medium. CloudTrail UpdateService 8m before the alarm | ran 0→1, stable | delegated | model check healthy, **alarm OK 09:19 PM**. Gateway checks still failing (see F3) → **hard stop** + handoff | 7m39s to alarm OK (triage start 09:11:37 PM) |
| 2a. Spend (unplanned) | **alarm** `gateway-bedrock-spend` → `watch` (09:50 PM) | `none`, medium: spend came from direct Bedrock `Converse` calls by an IAM user, not the gateway (route local, 0 ALB requests) → **escalated** | none | none | alarm cleared after destroy (the caller was another session's eval run) | n/a (escalation in 2m41s) |
| 2b. Latency (p95) | **alarm** `gateway-response-time-p95` → `watch` (09:52 PM), **all 4 checks passing** | `ecs-scale-service model 1→2`, medium: model CPU 98%, p95 4.9 to 8.1 s | not run | delegated **refused**: hard stop from 1b, human-only until 13 Dec 3:50 PM UTC | p95 back to OK at about 10:04 PM under continued load, from Application Auto Scaling (no runbook) | about 11 min, autoscaling |
| 2c. Model CPU | **alarm** `model-cpu` → `watch` | `ecs-scale-service model 1→2` | not run | delegated **refused** (hard stop) | n/a | n/a |
| 2d. Running < desired | **alarm** `model-running-tasks` → `watch` | `none`, high: "normal scale-out lag" → escalated | none | none | n/a | n/a |
| 3. Bad deploy → rollback | not run | — | — | the hard stop makes every runbook human-only, and the owner ordered destroy at 10:07 PM | — | — |
| E. Bench matrix / cold start | started 10:05 PM | — | stopped at the owner's destroy order (incomplete) | — | no numbers recorded | — |
| F. Destroy + sweep | `infra-pilot destroy` | — | 76/76 destroyed | delegated | 17 regions swept: **0 billable resources** | 6m06s |

## Evidence per drill (copied from `.infra-pilot/runs/llm-gateway-demo`, redacted)

Redaction: the account ID is shown as `<account-id>`, the operator IP as `<operator-ip>`, the load balancer
DNS as `<alb-dns>`, people as "owner", emails as `<email>`, and local paths as `<repo>`.

- `deploy-a/`: review, approval (delegated), terraform log, trace.
- `drill-1-model-down/`
  - `fault-20261211T195558Z/`: `model-down` (desired 1→0), delegated fault approval.
  - `watch-…/` and `triage-20261211T200443Z-ai-429-escalated/`: started by the alarm. The AI provider returned 429, so the triage escalated with a `handoff.md` and changed nothing (fail-safe).
  - `triage-20261212T154157Z-runbook-hard-stop/`: evidence (alarm, CloudTrail, ECS events), investigation, proposal, `approval.json` (delegated, grant r2), `actions.log`, result (`hard_stop: true`), handoff.
  - `redeploy-1-blocked-redraft/`: the unintended redraft (F2). Gates blocked it and I stopped it before approval. Nothing was applied.
  - `redeploy-2-operator-cidr/`: the reviewed fix for the operator IP (SG rule swap plus new task revisions). 4/4 healthy.
- `drill-2-latency-and-spend/`: `watch-20261212T162003Z/` and four alarm-started triages (spend escalated, p95 refused, CPU refused, scale-out lag escalated).
- `destroy/`: destroy review, approval and terraform log.

## Findings and fixes (commits on `w3-drills`)

| # | Finding | Root cause | Fix |
|---|---|---|---|
| F1 | `fault --scenario model-down` asked for `--service` on the gateway+model stack | candidates were filtered by runtime only | `f19e0d6`: model-* scenarios pick the only model server service (test in `cmd/infra-pilot/triage_test.go`) |
| F2 | A routine redeploy redrafted the reviewed spec and regenerated Terraform (CloudFront added, Bedrock policy dropped, plan -10/±7). Gates blocked it. | change detection compared the committed v1 `app-profile.json` with the v2 scanner. Only `schema_version` differed, but it counted as a structure change | `4a80386`: `sameProfile` ignores `schema_version` (test `TestSameProfileIgnoresSchemaVersion`) |
| F3 | Drill 1b hard stop: the gateway checks failed before and after the runbook | **not a timing issue and not a gateway fault.** Both gateway checks timed out (`context deadline exceeded`) *before* the runbook as well. The ALB security group allowed only the operator's IP from deploy time, and that IP changed overnight. The ALB target was healthy, and the triage reported this itself ("no runbook covers that") | operational: redeploy with the current operator CIDR (done, 4/4). The guardrail behaved as designed and was not changed. Recommendation (not implemented): a pre-flight that tells "checker IP not in `operator_cidrs`" apart from "service unhealthy" |
| F4 | A failed `claude -p` put its whole JSON result (session ids, usage, credential expiry) into result.json and handoff.md | the error wrapped the raw stdout | `8005452`: one-line summary, e.g. `claude-code: AI provider unavailable: HTTP 429 usage_limit_reached: …`; still retryable (tests in `internal/llm/claude_error_test.go`) |
| F5 | The spend alarm fired for spend that was not this stack's | `AWS/Bedrock` token metrics are per model and account-wide; another workload in the account called Bedrock | the triage identified it correctly (CloudTrail `Converse` by an IAM user) and escalated. Captured as eval fixture `evals/triage/21-live-spend-outside-gateway.yaml` (`a8a94b4`). Recommendation: per-caller attribution (Bedrock invocation logging or a dedicated account) |
| F6 | The approval line "Approved by delegation" printed before "not approved: … only a typed human approval" | the hard-stop tier check runs after the delegation is resolved | cosmetic. Not changed |
| F7 | p95 alarm at 12 in parallel while request-count autoscaling (100 req/min per task) had not yet scaled | the load was concurrency-bound (about 80 req/min with queueing), below the scaling target | autoscaling did scale out later and p95 recovered with no runbook. Consider a latency-based or lower request target |
| F8 | Evidence sent to the AI contains the operator IP (gateway access logs) and the IAM user's email (CloudTrail actor) | the redaction masks secrets and account IDs only | not changed. Committed copies are redacted. Recommend masking IPs and emails in evidence |

### Follow-up fixes (branch `w3-polish`, before the owner's final runs)

| Finding | Fix |
|---|---|
| F3 operator IP drift | `triage` and `watch` compare this machine's public IP (checkip, as the deploy) with the stack's `operator_cidrs` (new sensitive root output, else `TF_VAR_operator_cidrs`). When it is not allowed they say "checks will fail because your IP changed: redeploy or update operator_cidrs", mark the timed-out URL checks "unreachable from operator (IP not allowed)", escalate, and never count them toward a hard stop. `scripts/week3-final-runs.sh` checks the same before every drill and with `--check-ip` |
| F5 spend alarm attribution | documented in `docs/LLMOPS-OPERATIONS.md` §6.3a; triage adds the limit to the evidence of every spend alarm |
| F6 message order | the approval decision is printed once, after the tier and hard-stop checks |
| F8 personal data | emails become `<redacted-email>` (ARNs keep `user/`), the operator's addresses `<operator-ip>` and CloudTrail source IPs `<source-ip>` in the prompt, tool output, evidence, investigation and handoff |
| Load generator | `bench.py --min-seconds` is now also the level's upper time bound (`--max-seconds` to set it apart); the count no longer extends a timed run (it ran 21 min instead of 8) |

All Go checks pass on `w3-drills`: `gofmt`, `go vet ./...`, `go test ./...` and `staticcheck ./...`.

## What the owner's final runs must cover (delegation could not)

1. Any runbook heal with re-verify, because drill 1b's hard stop makes runbooks human-only until 13 Dec 3:50 PM UTC (typed `yes` only):
   model-down → `ecs-scale-service` → healed, and p95 → `ecs-scale-service model 2` → p95 OK.
2. Drill 3, bad deploy → `ecs-rollback-task-definition` (`fault --scenario model-oom` or `model-slow`, then the alarm, `watch`, rollback and re-verify).
3. The Week 2 live measurements: `make llmops-bench-matrix` and `make llmops-cold-start`. The `LLMOPS-BLUEPRINT.md` placeholders stay "to be measured" because nothing was measured.
4. Before the final runs, check that the operator's public IP is still in `operator_cidrs` (F3). Redeploy if it changed.

## Cost

The stack ran for about 21.5 h (12:52 AM to 10:14 PM), at roughly $0.19/h for 1 gateway and 1 model task (model at 0 for 20 h), plus the ALB,
NAT and Container Insights. That is about $4 to $6 by the built-in estimate. The 09:35 PM to 10:15 PM Bedrock spend (about $10/h) came from another
session's eval run, not this stack.
