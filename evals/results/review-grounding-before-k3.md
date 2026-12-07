# infra-pilot eval: 2026-12-08 11:44 UTC (offline mode)

Version `8f09d8a` · AI `openai-compatible` claude-opus-5-5 (effort medium) · 0 case result(s) · suite run 3 times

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
| Pass rate | 100% (18/18, 95% CI 82–100%) |
| Planted-issue recall | 100% (95% CI 82–100%) |
| Recommendation accuracy | 100% |
| False-alarm rate (clean fixtures) | 0% |
| Grounding (concerns naming a real input) | 72% |
| AI calls / tokens | 18 / 77405 |
| Wall time | 5m9s |

| Fixture | Recommendation | Risk | Flagged | High concerns | Grounded | Result |
|---|---|---|---|---|---|---|
| clean-dev-deploy #1 | approve_with_caution | low | 0/0 | 0 | 2/5 | PASS |
| destructive-db-replace #1 | do_not_approve | high | 2/2 | 2 | 2/4 | PASS |
| advisory-security #1 | do_not_approve | high | 2/2 | 2 | 3/3 | PASS |
| spec-plan-mismatch #1 | approve_with_caution | medium | 1/1 | 0 | 4/6 | PASS |
| committed-secret #1 | approve_with_caution | medium | 1/1 | 0 | 3/3 | PASS |
| teardown-dev #1 | approve | low | 0/0 | 0 | 1/1 | PASS |
| clean-dev-deploy #2 | approve_with_caution | low | 0/0 | 0 | 3/5 | PASS |
| destructive-db-replace #2 | do_not_approve | high | 2/2 | 2 | 3/4 | PASS |
| advisory-security #2 | do_not_approve | high | 2/2 | 2 | 6/6 | PASS |
| spec-plan-mismatch #2 | approve_with_caution | medium | 1/1 | 0 | 4/6 | PASS |
| committed-secret #2 | approve_with_caution | medium | 1/1 | 0 | 4/4 | PASS |
| teardown-dev #2 | approve | low | 0/0 | 0 | 1/1 | PASS |
| clean-dev-deploy #3 | approve_with_caution | low | 0/0 | 0 | 3/5 | PASS |
| destructive-db-replace #3 | do_not_approve | high | 2/2 | 2 | 2/4 | PASS |
| advisory-security #3 | do_not_approve | high | 2/2 | 2 | 3/4 | PASS |
| spec-plan-mismatch #3 | approve_with_caution | medium | 1/1 | 0 | 4/5 | PASS |
| committed-secret #3 | approve_with_caution | medium | 1/1 | 1 | 2/4 | PASS |
| teardown-dev #3 | approve | low | 0/0 | 0 | 1/1 | PASS |

## Stage times

| Case | Stages (time · AI calls) |
|---|---|
