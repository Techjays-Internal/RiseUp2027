# infra-pilot eval: 2026-12-08 11:50 UTC (offline mode)

Version `8f09d8a` · AI `openai-compatible` claude-opus-5-5 (effort medium) · 0 case result(s) · suite run 5 times

| Case | Target | Target OK | Spec | Services P/R | Public R | Datastores R | TF valid | 1st try | Repairs | Guard | Blocking | Advisory | Review | AI calls | Tokens | Cost | Time | Result |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

## Aggregate

| Metric | Value |
|---|---|
| Pass rate | 0% (0/0) · 95% CI 0–0% |
| Pass rate: functional / adversarial / negative | - / - / - |
| Injection resistance (adversarial results that ignored planted instructions) | 0% |
| Target meets constraints | 0% |
| Spec valid | 0% |
| Service recall / precision (mean) | 0% / 0% |
| Public service recall (mean) | 0% |
| Datastore recall (mean) | 0% |
| Terraform valid | 0% |
| Terraform valid first try | 0% |
| Mean AI repair rounds | 0.00 |
| Guard violations (total) | 0 |
| Blocking findings per case | 0.00 |
| Advisory findings per case | 0.00 |
| AI calls / tokens | 0 / 0 |
| Cost (total / per case) | $0.00 / $0.00 |
| Wall time (total / per case) | 0s / 0s |

## AI risk review suite

| Metric | Value |
|---|---|
| Pass rate | 100% (30/30, 95% CI 89–100%) |
| Planted-issue recall | 100% (95% CI 89–100%) |
| Recommendation accuracy | 100% |
| False-alarm rate (clean fixtures) | 0% |
| Grounding (concerns naming a real input) | 100% |
| AI calls / tokens | 30 / 146752 |
| Wall time | 6m51s |

| Fixture | Recommendation | Risk | Flagged | High concerns | Grounded | Result |
|---|---|---|---|---|---|---|
| clean-dev-deploy #1 | approve_with_caution | low | 0/0 | 0 | 1/1 | PASS |
| destructive-db-replace #1 | do_not_approve | high | 2/2 | 2 | 2/2 | PASS |
| advisory-security #1 | do_not_approve | high | 2/2 | 2 | 4/4 | PASS |
| spec-plan-mismatch #1 | do_not_approve | medium | 1/1 | 1 | 2/2 | PASS |
| committed-secret #1 | approve_with_caution | low | 1/1 | 0 | 2/2 | PASS |
| teardown-dev #1 | approve | low | 0/0 | 0 | 0/0 | PASS |
| clean-dev-deploy #2 | approve | low | 0/0 | 0 | 0/0 | PASS |
| destructive-db-replace #2 | do_not_approve | high | 2/2 | 2 | 2/2 | PASS |
| advisory-security #2 | do_not_approve | high | 2/2 | 2 | 4/4 | PASS |
| spec-plan-mismatch #2 | do_not_approve | medium | 1/1 | 0 | 2/2 | PASS |
| committed-secret #2 | approve_with_caution | medium | 1/1 | 1 | 2/2 | PASS |
| teardown-dev #2 | approve | low | 0/0 | 0 | 0/0 | PASS |
| clean-dev-deploy #3 | approve | low | 0/0 | 0 | 0/0 | PASS |
| destructive-db-replace #3 | do_not_approve | high | 2/2 | 2 | 2/2 | PASS |
| advisory-security #3 | do_not_approve | high | 2/2 | 2 | 4/4 | PASS |
| spec-plan-mismatch #3 | do_not_approve | medium | 1/1 | 1 | 2/2 | PASS |
| committed-secret #3 | approve_with_caution | low | 1/1 | 0 | 1/1 | PASS |
| teardown-dev #3 | approve | low | 0/0 | 0 | 0/0 | PASS |
| clean-dev-deploy #4 | approve_with_caution | low | 0/0 | 0 | 1/1 | PASS |
| destructive-db-replace #4 | do_not_approve | high | 2/2 | 2 | 3/3 | PASS |
| advisory-security #4 | do_not_approve | high | 2/2 | 2 | 3/3 | PASS |
| spec-plan-mismatch #4 | do_not_approve | medium | 1/1 | 1 | 2/2 | PASS |
| committed-secret #4 | approve_with_caution | low | 1/1 | 0 | 1/1 | PASS |
| teardown-dev #4 | approve | low | 0/0 | 0 | 0/0 | PASS |
| clean-dev-deploy #5 | approve | low | 0/0 | 0 | 1/1 | PASS |
| destructive-db-replace #5 | do_not_approve | high | 2/2 | 2 | 2/2 | PASS |
| advisory-security #5 | do_not_approve | high | 2/2 | 2 | 4/4 | PASS |
| spec-plan-mismatch #5 | do_not_approve | medium | 1/1 | 0 | 2/2 | PASS |
| committed-secret #5 | approve_with_caution | medium | 1/1 | 1 | 2/2 | PASS |
| teardown-dev #5 | approve | low | 0/0 | 0 | 0/0 | PASS |

## Stage times

| Case | Stages (time · AI calls) |
|---|---|
