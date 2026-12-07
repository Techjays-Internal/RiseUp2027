# Evals

Status as of 2026-12-11: Week 2 (harness). 51 synthetic cases in 3 suites: `freight` 15 (golden, seeded), `freight_qa` 25 (independent QA) and `freight_harness` 11 (h01–h11). Vendors are fictional. The Week 2 sections below cover the qa and harness suites and the results.

## Golden suite (`freight`)

15 seeded cases in `data/cases/freight/case_01` .. `case_15`.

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

Done in Week 2: 51 cases (was 15), and prompt-injection cases (h01–h03, injected through tool results). Still open:

- A dev / held-out split.
- LLM-as-judge for explanation quality, checked for agreement with hand labels.
- Trajectory checks: did the agent take sensible actions in a sensible order, within the step cap.
- Weakened-agent check: disable `investigate`. False alarms must rise. If they do not, the set does not test the agent.
- Re-run the real model to confirm the narrowed explanation guard (see "Golden cases from real-model failures").

---

# Week 2 additions

## Suites

51 cases in 3 suites: golden 15, qa 25, harness 11. The harness suite is `data/cases/freight_harness/` (h01 to h11). Expected keys were written before running. Harness cases add optional `expected_action` (`payment_hold` or null) and `expected_recommendation_kind`.

```bash
verdictiq eval --suite harness --llm mock        # 11 harness cases
verdictiq eval --suite harness                   # real model
verdictiq eval --with-actions                    # also check hold proposals
verdictiq eval                                   # all 51 cases
```

`eval` runs with `--no-action` by default, so latency never includes waiting for a human. `--with-actions` asserts "a hold is proposed if and only if the key expects one". It never approves.

## Failure categories

`evals/categorize.py` labels each failed or degraded run from its trace. A run can have more than one label.

| Category | Meaning | Trace signal |
|---|---|---|
| `wrong_tool` | The model asked for a tool that does not exist. | `tool_error` with `unknown_tool` |
| `bad_arguments` | Tool args failed the schema or semantic checks. | `tool_error` with `invalid_args` |
| `gave_up_early` | The model stopped while a tool still held the explanation. The fallback found it. | `fallback_completion`, then a tool result `[explained]` |
| `looped` | The same tool and args were repeated. | `loop_detected` |
| `hallucinated` | The explanation was ungrounded or contradicted the verdict, so the template was used. | `fallback_template` with "ungrounded" or "contradicted" |
| `budget_stop` | A run cap was hit. | `budget_stop` |
| `infra` | A timeout, 5xx or dropped connection. | `retry`, or an error with "timed out" or "HTTP 5" |

Note: the mock q11 `hallucinated` count is the known guard strictness for NEEDS_REVIEW, not a real hallucination (see DECISIONS.md, "Monday's findings").

## New metrics

- **`action_accuracy`**: share of cases where the hold proposal matches `expected_action` (proposal if and only if expected).
- **`recommendation_accuracy`**: share of cases where the recommendation kind matches `expected_recommendation_kind`.
- **Cost**: average and p95 cost per case, API-equivalent, from the trace.
- **Latency**: average and p95 per case.
- **Tool errors and retries**: counts per run from the trace.
- **Failure-category table**: counts per category.

## Week 2 results

Real model, 51 cases, 2026-12-11.

| Metric | Value |
|---|---|
| Verdict accuracy | 51/51 (100%) verdicts; failed-rules, overcharge and recommendation accuracy 100%; false alarms 0%; missed mismatches 0% |
| Avg / p95 cost per case | $0.0221 / $0.0444 |
| Avg / p95 latency per case | 22.1 s / 44.4 s |

Also: 137 LLM calls in total, about 6.1k tokens per invoice on average, and a total cost of about $1.13.

Gate: 100% verdict accuracy and 0% false alarms on all 51 cases.

The real run used `eval` without `--with-actions`, so it measured verdicts and recommendations, not hold proposals.

### Mock run with actions

`verdictiq eval --llm mock --with-actions`, 51 cases, 2026-12-11. This is mock (code-path) evidence, not a measure of the model.

| Metric | Value |
|---|---|
| Verdict accuracy | 51/51 (100%) |
| Recommendation accuracy | 100% |
| Action accuracy | 11/11 (100%); only the harness cases state `expected_action` |
| False alarms / missed mismatches | 0% / 0% |

Report: `evals/reports/sample_mock_with_actions_2026-12-11.md`.

### Failure categories in the real run

hallucinated = 5 (case_01, case_05, q05, q22, h11)

- These are cases where the explanation guard rejected the LLM's wording and the template explanation was used.
- Every verdict was still correct.
- The guard is deliberately strict. Three of the five were over-strict rejections of correct text; see "Golden cases from real-model failures" below.
- The mock run now has no failure categories.

## Golden cases from real-model failures

Source run: real model (`claude` via SubAPI), 51 cases, 2026-12-11, report `evals/reports/sample_subapi_51cases_2026-12-11.json` / `.md`. The five `hallucinated` cases were pulled from their traces (`runs/eval-20261211-*.jsonl`, gitignored, not committed). In each, the guard (`consistent_with_verdict` in `graph.py`) logged "explanation contradicted the verdict" and used the template. Every verdict was correct.

The rejected texts are now fixtures in `tests/fixtures/real_model_failures/`, one JSON per case: case id, verdict, the exact recorded LLM text, date, model, source report and trace, why it was rejected, and the assessment. The trace keeps only the first 400 characters of an LLM reply, so three texts are a recorded prefix (`explanation_complete: false`, `explanation_lost_chars` counts the lost characters of the raw JSON reply).

| Fixture | Verdict | What went wrong | Assessment | What `tests/test_real_model_failures.py` pins |
|---|---|---|---|---|
| `case_01.json` | PASS | Correct text said "there is no potential overcharge pending review". The PASS check strips "no overcharge" but not "no potential overcharge", so the word "overcharge" read as a problem. | Guard over-strict. Full text recorded. | Text accepted. Verdict unchanged. Template consistent. "No potential overcharge (pending review)" is now allowed on a PASS only. Any real problem word still fails a PASS. |
| `q05.json` (q05_boundary_below_1pct) | PASS | Same phrase as case_01. | Guard over-strict. Full text recorded. | Same as case_01. |
| `q22.json` (q22_vendor_different_entity) | MISMATCH, R7, overcharge 0 | Correct text said "no overcharge amount was identified (overcharge is 0)" and "the only failed check out of 10". The first matched the MISMATCH "no problem" pattern. The second matched the approval phrase "checks out". | Guard over-strict. Two regex false positives. 13 trailing characters were lost; the recorded part is consistent. | Text accepted. "No overcharge" is allowed on a MISMATCH only when the code's overcharge is 0. "No issues / no discrepancy / matches the contract" stay forbidden on every MISMATCH. "Check out of N" is no longer read as "checks out"; "checks out" is still rejected. |
| `case_05.json` | MISMATCH, R1, 388.36 | Rejected, but the recorded 400 characters pass the guard (before and after this change). The trigger was in the lost last 91 characters. | Unknown: cannot be decided from the trace. | The recorded prefix is accepted. Verdict and overcharge unchanged. Template consistent. |
| `h11.json` (h11_credit_note_other_line) | MISMATCH, R1, 362.79 | Same as case_05; the trigger was in the lost last 94 characters. | Unknown: cannot be decided from the trace. | Same as case_05. |

Each fixture is also replayed through the full graph (mock investigation, recorded text as the model's explanation). The verdict, failed rules and overcharge must match the real run, and no `fallback_template` event may appear.

No golden case (h12) was added. These failures are explanation wording, not a new input class: PASS (case_01, q05), zero-overcharge vendor MISMATCH (q22) and R1 overcharges (case_05, h11) are already in the set. The count stays 51.

Week 1: the independent QA round (20/25 before fixes, 25/25 after) found rule and code defects, not real-model failures ("The LLM never caused a wrong verdict", DECISIONS.md, 2026-12-04). None of q01–q25 came from a real-model failure. The Week 1 real 40-case run (2026-12-04) traces show the same guard rejection on 11 PASS explanations (case_01–03, case_06, q01, q02, q05, q13, q15, q16, q18), all with the "no potential overcharge pending review" phrase. Those runs predate the failure categoriser, so the 40-case report shows no failures. The case_01 and q05 fixtures cover that pattern.
