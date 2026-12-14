# Example 3: real redeploy of llm-gateway-demo blocked by the pipeline gates (12 December 2026)

## Source

A real `infra-pilot deploy` of `deployments/llm-gateway-demo` (dev) against the bootcamp AWS account during
the Week 3 drills, run `20261212T155122Z`. Plan only: the gates blocked it, the engineer stopped it, and
nothing was applied. The full, redacted run record is in
[`docs/runs/week3-drills-20261212/drill-1-model-down/redeploy-1-blocked-redraft/`](../../../runs/week3-drills-20261212/drill-1-model-down/redeploy-1-blocked-redraft/)
(`run.json`, `review.md`, `terraform.log`, `trace.jsonl`); finding F2 in
[`docs/runs/week3-drills-20261212/README.md`](../../../runs/week3-drills-20261212/README.md).

Unlike the other two examples, this one was not constructed: nobody introduced the regression on purpose.
It is the pipeline's own gates catching an unintended change on a live stack.

| File | Content |
|---|---|
| `gate-excerpt.txt` | Stage results of every plan/gate/review round, the remediation attempt, and the final gate report (tools and findings), copied from `run.json` |
| `plan-excerpt.txt` | The resource headers of the plan, the dropped operator-IP rule, the added CloudFront distribution and the plan summary, copied from `terraform.log` |

Redaction: the committed run already masks the account ID (`<account-id>`), the operator IP
(`<operator-ip>`) and the load balancer DNS (`<alb-dns>`); the excerpts also leave out security-group and
rule IDs. No account ID or IP address appears in this folder.

## What the plan tried

A routine redeploy should have been a no-op. Change detection wrongly treated the committed application
profile as changed (only its `schema_version` differed), so infra-pilot redrafted the reviewed spec and
regenerated the Terraform. The new plan (`Plan: 11 to add, 8 to change, 17 to destroy`, of which 7 are
replacements) would have:

- replaced the ALB, its listener, target group and security group, and **dropped the listener rule that
  allowed only the operator's IP**;
- opened the ALB listener to `0.0.0.0/0` in the first draft, then (after the automatic remediation) put a
  new CloudFront distribution in front of it, which the reviewed spec does not contain;
- deleted the gateway task-role policy (the Bedrock permission) and the S3 gateway VPC endpoint.

## Which gates blocked it

| Round | Gate | Finding | Result |
|---|---|---|---|
| 1 | Checkov `CKV_AWS_260` | `module.alb` listener ingress from `0.0.0.0/0` on port 80 | blocking (not in the risk register: the register entry for this stack explicitly excludes it) |
| 1 | AI risk review | medium risk | do not approve |
| 2-3 (after remediation) | Checkov `CKV_AWS_305` | `module.gateway_cdn` CloudFront distribution | blocking (not accepted) |
| 2 | AI risk review | medium risk: operator allowlist dropped, unrequested CloudFront entry point, Bedrock policy and S3 endpoint deleted | do not approve |

Conftest, gitleaks and the application-secret scan passed; 13 other findings were accepted through the
risk register (`infra-pilot.aws.yaml`) and 2 were advisory. The self-remediation loop made one attempt and
stayed blocked; the third review round timed out (`claude -p`, 6 minutes), which leaves the plan blocked.

## How it was resolved

**Not applied, root cause fixed.** The engineer stopped the run before any approval. The cause was in
change detection, not in the plan: `sameProfile` now ignores `schema_version` (commit `4a80386`, test
`TestSameProfileIgnoresSchemaVersion`). The reviewed fix for the real problem of the day (the operator IP
had changed) was then deployed separately as `redeploy-2-operator-cidr/` (4/4 healthy).

This example is evidence only: CI does not replay it (`scripts/ci-policy.sh` replays the Conftest
examples), because the blocking findings come from Checkov on a real-account plan that is not committed.
