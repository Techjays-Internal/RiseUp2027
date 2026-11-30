# Evals

Status: Week 1 placeholder. The full eval plan is Week 3.

## Current golden set

15 synthetic, seeded cases in `data/cases/freight/case_01` .. `case_15`. Vendors are fictional.

| Cases | Scenario | Expected verdict |
|---|---|---|
| 01–03 | Clean invoices | `PASS` |
| 04–05 | Rate above contract | `MISMATCH` |
| 06 | Rate +0.5% (rounding, inside 1% tolerance) | `PASS` |
| 07 | Quantity x rate wrong | `MISMATCH` |
| 08 | Total wrong | `MISMATCH` |
| 09 | Duplicate invoice number | `MISMATCH` |
| 10 | Invoice date outside contract term | `MISMATCH` |
| 11 | No contract for vendor | `CANNOT_CHECK` |
| 12 | Amendment explains higher rate | `PASS_EXPLAINED` |
| 13 | Stale amendment A1 vs newer A2 (precedence) | `PASS_EXPLAINED` |
| 14 | Overcharge cancelled by a credit note | `PASS_EXPLAINED` |
| 15 | Two amendments, same effective date, different rates | `NEEDS_REVIEW` |

## Run

```bash
verdictiq eval --pack freight_ratecard            # real LLM via SubAPI
verdictiq eval --pack freight_ratecard --llm mock # deterministic, no SubAPI
```

Mock runs prove the pipeline. Only SubAPI runs measure the agent's own choices.

## Metrics printed

- **Verdict accuracy** — share of cases where the verdict equals the expected verdict.
- **False-alarm rate** — innocent cases (expected `PASS` or `PASS_EXPLAINED`) that were flagged `MISMATCH`.
- **Missed-mismatch rate** — expected `MISMATCH` cases that were not flagged `MISMATCH`.
- **Average latency** per case.
- **Average tokens** per case (and estimated API-equivalent cost).

Reports are written to `evals/reports/`.

## Week 3 plan

- Grow to 50+ cases, with a dev / held-out split.
- LLM-as-judge for explanation quality, checked for agreement with hand labels.
- Trajectory checks: did the agent take sensible actions in a sensible order, within the step cap.
- Weakened-agent check: disable `investigate`. False alarms must rise. If they do not, the set does not test the agent.
- Prompt-injection cases (instructions hidden in invoice notes).
