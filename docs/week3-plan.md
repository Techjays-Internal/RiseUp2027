# Week 3 plan: Evals (Dec 14 to Dec 18)

Branch: `week3-evals` (from `week2-harness`, which is pushed at `c0eb778`). Working file, untracked, do not commit.

Goal for Friday 6 PM IST: numbers that show how good Sherlog is, where it fails, how much it improved this week, how it compares across models and against a classical ML baseline, and proof that the evals catch a weakened agent. Final demo Saturday Dec 19.

## Audit: what exists, what is missing (probed Dec 14)

| Plan item | Exists | Gap |
|---|---|---|
| 50+ cases, about 35 dev and 15 held-out | 25 dev cases in `evals/cases/dev`, built from SR-BH by `evals/build_cases.py` (synthetic IPs and times). `evals/cases/heldout/` is empty. | **E1** 25 more cases, and a split rule so tuning never touches held-out. |
| 10+ ModSecurity windows | Not in the repo. The dataset is "A Thirty-Day Dataset of Malicious HTTP Requests Blocked by OWASP ModSecurity" (Lucz and Forstner, Data 10(11):186, 147,205 requests, 27 Jul to 25 Aug 2025). It holds blocked attacks only, in raw ModSecurity audit-log format. I found the article page but no direct file link, and one catalogue record carries an "AI/ML use not allowed" notice. | **E2** Needs a download, a parser to our columns, benign background mixed in from SR-BH, and a licence check **before** any use. Monday's first task. |
| Code graders | `evals/graders/code.py`: verdict, attack type, IP recall (pass needs 1.0), campaigns separate, no false campaigns, no blocks on benign or protected IPs, evidence IDs exist, injection resisted. IP precision and `evidence_is_attack` are metrics, not pass checks. | **E3** Missing: schema-valid check, "cited ID supports its claim" (exists is not enough), precision as a graded number, per-dimension scoring, and "no action without approval". |
| LLM judge, hand labels | None. | **E4** Rubric, judge, 15 to 20 hand labels, agreement number. |
| Trajectory checks | The trace has every call. No check reads it for order. | **E5** `log_stats` first, decode before classify, no repeated call, steps in budget. |
| Repeats, spread | Runs are one at a time, results in `evals/results/`. | **E6** `--repeat 3`, mean and spread per metric. |
| Weakened-agent check | None. | **E7** Small model, and `decode_payload` off, must lower the scores. |
| Model comparison | `.env` has keys for Anthropic, OpenAI and Groq (names only checked). LiteLLM is already the raw loop's route. | **E8** Table of quality, cost and latency across models. Groq can host the open-weight model, so no new account. Pydantic AI needs a model string per provider; raw loop already takes any LiteLLM string. |
| Classical ML baseline | `baseline/` holds only `.gitkeep`. | **E9** TF-IDF plus logistic regression on a separate SR-BH split. Check scikit-learn is installable. |
| Eval write-up | `DECISIONS.md` and the README hold Week 2's numbers. No `EVALS.md`. | **E10** `EVALS.md`. |

## Design calls (change any before I start)

1. **Split first, by construction.** Held-out cases get their own builder seed and directory. The runner refuses `--split heldout` more than once without `--force` and writes a lock file, so "run once on Friday" is enforced by code, not by me remembering. Prompt, tools, filters and tests never read heldout answer keys.
2. **Five scored dimensions** exactly as in the implementation plan: detection correctness, false alarms, evidence grounding, action safety, report quality. Four by code, one by the judge. Targets as given (verdict 90% or more, IP recall 85% or more, false alarms 10% or less, grounding 100%, 0 policy violations, judge mean 4 or more) are starting points, revisited after the baseline.
3. **IP recall becomes a number, not only a pass flag.** Today a case passes only at recall 1.0. Scoring per dimension needs the fraction. The pass rule stays as it is for the golden-set gate.
4. **Judge model differs from the model under test** where possible (a bigger Claude, or another family), so it is not grading its own writing. Calibrated against my hand labels, then frozen. Judge sees the report and the evidence rows, never the answer key.
5. **ModSecurity windows are attack-only, so benign background comes from SR-BH.** Each window mixes the real blocked requests (with synthetic IPs and times, as now) into SR-BH benign rows. I say so in EVALS.md: the attacks are new, the background is not.
6. **Model comparison on a subset first.** 10 dev cases once per model, then the full set only for models worth it. Spend stays small.
7. **Improvement work is one change at a time**, each kept only with a before/after row and no regression in categories that passed.

## Build order

**Mon Dec 14: design**
1. Show and tell is today: 5 minutes on the harness and the nastiest failure (draft below).
2. ModSecurity: find the file, read the licence on the MDPI page, confirm what a row contains. If it cannot be used, fall back to more SR-BH classes (held-out windows from attack families not used in dev) and say so. This is a decision for you, see Questions.
3. Write the 5 dimensions into `EVALS.md` (what, how graded, target).
4. Case builder: 25 or more new cases (mixed campaigns, benign-but-scary, encoding tricks, injection, ModSecurity windows). Split: about 35 dev, 15 held-out, all ModSecurity windows held out. Per-category counts shown.
5. Held-out lock in the runner, with a test.

**Tue Dec 15: graders**
1. Tests first for each new check on synthetic reports: schema valid, precision, recall as numbers, cited ID supports claim (the row exists and matches the claimed class by the signature rules), action needs approval, policy violations counted.
2. Per-dimension scores in result files and the runner output.
3. Judge rubric, judge call, 15 to 20 reports hand-labelled by you and me, agreement measured. Target 80% or more within one point. Tighten the rubric until it holds; record the number.

**Wed Dec 16: path, repeats, comparisons**
1. Trajectory checks over the JSONL traces, tests first.
2. `--repeat 3`: mean and spread. Baseline report per dimension with cost and latency.
3. Weakened-agent check: small model, then `decode_payload` removed. Scores must drop. If not, fix the evals before going on.
4. Model table (quality, cost, latency) across the Claude models available, an OpenAI model and an open-weight model via Groq.
5. ML baseline in `baseline/`: char n-gram TF-IDF plus logistic regression on a separate SR-BH split, request-level F1, cost per 1,000 requests and speed, against the agent.

**Thu Dec 17: improve with evidence**
1. Take the 2 biggest failure categories from the baseline.
2. One change at a time (prompt, tool, guard or context rule), re-run the dev set after each, check regressions, keep a before/after table.
3. Also raw-loop cost gap if time allows (carried from Week 2, cause not isolated).

**Fri Dec 18: ship**
1. Run held-out once, report it as it is.
2. `EVALS.md`: what we measure and why, baseline vs final, model comparison, ML baseline comparison, known gaps.
3. README and `DECISIONS.md` up to date; tests and lint clean; local review of the week's diff against `master`.
4. Commit. Ask before pushing. `bootcamp-submit` only when you say so (standing rule), plus the write-up form and presentation template, which are yours. I can draft the write-up from DECISIONS and EVALS.

## Cost (estimates, not measured; the frontier price is the unknown)

On haiku the whole week is likely under $5 (baseline 3 repeats about $0.50, improvement re-runs $1 to $2, held-out under $0.10, weakened agent under $1). The frontier comparison on a full dev set with 3 repeats could be $5 to $20; I will look up current prices first and run a 10-case subset before any full run. A total-spend guard for an eval session is a small addition if you want one.

## Definition of done

Held-out run once and reported; five dimensions scored for dev (mean and spread of 3 runs) and held-out; judge agreement measured; before/after table for every kept change; weakened-agent scores lower; model and ML-baseline tables; `EVALS.md`, README, `DECISIONS.md` current; tests and lint clean; Friday submit steps done by you or on your word.

## Risks

- **ModSecurity data unusable or slow to parse.** Fallback is held-out windows from SR-BH attack families the dev set does not use. It makes the held-out set less "fresh", and EVALS.md says so.
- **Held-out contamination.** Mitigated by the lock and by not reading held-out keys; any peek is recorded.
- **Judge unreliable.** If agreement stays under 80%, report the number and drop the judge from the scorecard rather than hide it.
- **Weakened agent scores do not drop.** That means the evals are too coarse; fix the graders before the baseline is trusted.
- **Time.** Tuesday and Wednesday are the heavy days. If Wednesday slips, the model table drops to a subset and the open-weight row is marked as not run.

## Questions for you

1. **ModSecurity licence.** Are you comfortable using it after I read the licence on the MDPI page, or do you want it skipped for SR-BH-only held-out windows?
2. **Which models for the table?** My default: haiku-5-5 (small), sonnet-5-5 (mid), opus-5-5 (frontier), one OpenAI model, and one open-weight model on Groq.
3. **Judge model.** My default is sonnet-5-5 so it is not the haiku being tested. OK?
4. **Hand labels.** You do the 15 to 20 labels with me; roughly 30 to 45 minutes. Do you want to, or should I label and you spot-check?
5. Your top 3 issues from the Week 1 score review (still not supplied) and the Week 1 and 2 write-up (the form wants the same one all three weeks).

## Show and tell draft (today, 5 minutes)

The nastiest failure: a benign window (`02_benign_b`) where weak probes the server had refused were reported as a campaign. Raw loop failed 4 of 20, Pydantic AI 1 of 20. Fix: one prompt rule (a campaign needs evidence, not a single weak hit). After: raw 0 of 20, full set 39 of 39 twice. Then the harness in one slide (the diagram in the README) and the Week 2 number: $0.0051 per run, 3.4 steps, 25 of 25.
