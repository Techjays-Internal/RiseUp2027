# Week 3 demo: 10 minutes

Everything shown comes from saved files, so the demo needs no live API calls. The only optional live step is the
judge-agreement re-run.

| Time | Show | Say |
|---|---|---|
| 0:00–1:00 | `EVALS.md`, Headline table | "Dev went from 92.6% to 100%. Held-out, run once, is 88.3%, with one unsafe failure. That gap is the point of today." |
| 1:00–2:30 | `EVALS.md`, "What is measured" table | Five dimensions: four graded in code, one by the judge. Why a correct status isn't enough: wrong reasons, extra paperwork, a false "ready", wasted calls. |
| 2:30–3:30 | `scripts/build_week3_cases.py`, `evals/splits.json`; run `uv run python evals/run_evals.py --split heldout` | 56 cases, including adversarial ones (fake policy update, portal message asking the AI to fake a red flag). The runner **refuses** the held-out set without `--final`, and `heldout_runs.log` has one line. |
| 3:30–5:00 | `evals/judge_set/agreement_log.md` | Rubric v1 agreed with the labels 90% of the time and still missed both planted factual errors. v2 forces claim-by-claim checking; v3 scores 100% overall. Caveat: the labels are AI-drafted and need a human pass. |
| 5:00–6:00 | `evals/reports/weak-1-gpt-4o-mini.md` | gpt-4o-mini scores 2.8% on the new suite; Week 2's checks would have passed it on 27 of 36 cases. |
| 6:00–8:00 | `evals/reports/03-change2-list-first.md`, then `06-baseline-vs-final-dev.md` | Change 2 cut cost by 21% and dropped the score to 85%, which the regression list caught. 2b and 3 fixed it. End state: 100% on dev, $0.020 per run, 8 tool calls instead of 17. |
| 8:00–9:30 | `evals/reports/07-heldout-final.md`, case_038 "Why" line | The model judged an MRI 10.8 months old as more than 12 months old and gave a false "ready". It's the same kind of date-arithmetic error Week 2 fixed for therapy weeks. Not fixed, on purpose: fixing it now would spoil the held-out set. |
| 9:30–10:00 | `EVALS.md`, "Known gaps" | Next week: compute the imaging lookback in code, get a human to re-label, and get a held-out set written by someone else. |

**Backup:** if anyone asks for a live run, `uv run python evals/run_evals.py case_028 --judge` takes about 10 s and costs about
$0.04. It shows the code-written summary from change 1.
