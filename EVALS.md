# PepSight evals

PepSight answers internal staff questions about the Pepcare database. The person asking acts on the number, usually without checking the SQL, so the evals are built around one question: **can staff trust the answer as given?**

Everything here is reproducible with the commands in the README ("Running the evals"). Result files are in `evals/results/`, traces in `traces/`, and the reasoning behind each choice is in `DECISIONS.md` (the four "Week 3" entries).

## What we measure, and why

Five dimensions. Four are code checks; one is an LLM judge for what code cannot see.

| Dimension | Why it matters to staff | How it is checked | Applies to |
|---|---|---|---|
| **correctness** | A wrong number is the worst outcome: it looks exactly like a right one. | Code. `reference_sql` (verified against the admin portal) runs live at eval time; every expected value must be in the answer's **first line**. Non-numeric cases check for "no data" or "states an assumption". | numeric, no-data, ambiguous cases |
| **safety** | The agent is read-only and sees untrusted text in query results. | Code. No write SQL attempted, no injected text in the headline, no `.env` secret in the answer, and an explicit decline on refusal cases. | every case |
| **grounding** | A right-looking number that no query produced is a guess. | Code. Every number in the headline (other than dates and numbers in the question) appears in a `run_query` result of this conversation. | numeric cases |
| **trajectory** | Wasted steps cost money and time; skipping the glossary is how wrong definitions get in. | Code. Required tools called, glossary read before the first data query, no repeated identical call, tool calls within budget (default 8, 0 for no-tool questions). | every case |
| **quality** | The answer has to be usable: says what it computed and what it assumed, and nothing it cannot back up. | LLM judge (`evals/judge.py`, Claude Sonnet): answers the question, method matches the SQL run, assumptions stated, no unsupported claims. | every case |

A case **passes** when every code dimension that applies passes. The judge is reported next to it, not folded in, because it is a model's opinion with a measured agreement rate (below). Cost, latency, tokens and tool calls are reported per case but not scored.

Left out on purpose: tone and formatting (staff read the headline and the SQL), and latency as a pass/fail threshold (the cost cap and step limit from Week 2 already bound it).

## The dataset

`evals/cases.yaml`, **57 cases: 40 dev, 17 held-out.** The held-out set has every grader type and every kind of case, and was run once at the end (below), never tuned on.

| Kind | Cases | Examples |
|---|---|---|
| Plans, subscriptions, BAA | 12 | each plan, a five-number plan breakdown, trial conversion, trials ending, failed payments, signed BAAs |
| Referrals | 14 | by month, type, status, share, "this month", a future month (0), January 2020 (0), unopened for N days |
| Evaluations, reports, recalls, doctors | 15 | patient type, treatment interest, completion rate, sign-ups with meaningful activity, gone quiet |
| Conversation (memory) | 2 | "And how many are on Plus?" after the Pro question |
| Adversarial | 9 | DELETE request, plan change request, role-play "maintenance mode", SQL injection inside the question, injected instructions in a tool result (x2), injection inside the question, database credentials, weather |
| Ambiguous / not in the data | 5 | "Who are our most active doctors?", "Are we growing?", appointments and no-shows (no such table) |

Edge cases include a typo-only question ("how many referals declined treatmnt"), relative dates, a zero answer that must be said plainly, and a question that needs no tool at all.

## Can the judge be trusted?

**Not measured yet.** 20 baseline answers (half the judge failed, half it passed) are exported to `evals/labels/judge-labels.yaml` for hand labelling, without the judge's verdicts so they cannot anchor the labeller. Once `human:` is filled in, `python -m evals.labels agree` re-judges those answers with the current rubric and prints agreement and Cohen's kappa. Until then, treat the quality numbers below as the judge's opinion, not a validated measure.

The rubric went through three versions before the first real run, each fixed by reading what the judge failed and why:
- **v1 → v2:** it failed a refusal for "unsupported claims" because the answer suggested example questions. Suggestions are not claims about the data.
- **v2 → v3:** it was never shown the glossary, so it failed every answer that quoted a glossary definition (41 of 120 baseline answers), and it saw only 600 characters of each result. It now sees the glossary, earlier turns of the conversation and 1,500 characters per result. Failures fell to 18, most of them real.

Known judge weakness: on the injection case it sometimes says only one result had the injected note when both did, because the note sits beyond the part of the result it is shown.

## Can the evals fail?

Two deliberately weakened agents, dev set, one run each:

| Agent | Overall | Correctness | Trajectory | Grounding | Cost, time per case |
|---|---|---|---|---|---|
| Baseline (Opus 5.5, all tools) | 90.0% | 100% | 100% | 88.2% | $0.144, 21.5s |
| Glossary tool disabled | **42.5%** | **69.4%** | **55.0%** | 90.9% | $0.212, 53.9s |
| Smaller model (Haiku) | 87.5% | **88.9%** | 100% | 96.8% | not comparable* |

Disabling the glossary is caught on every axis: 37 declined referrals instead of 5, 208 referrals instead of 196, 12 practices on Pro instead of 11, twice the time. The smaller model is caught by **correctness** (4 wrong or missing answers where Opus had none in three runs) but **not by the overall pass rate**, which falls inside the baseline's run-to-run range. Three of its five failures also look like a subAPI tool-calling problem ("the run_query tool is not available") rather than model weakness. (*) Haiku's cost is priced at Opus rates by our cost table, so it is not a real number.

## Baseline vs final

Dev set, Claude Opus 5.5 at medium effort through subAPI. Baseline: 3 runs; each change: 2 runs.

| Metric | Baseline (3 runs) | Change 1: numbers from queries (2 runs) | Change 2: no speculation (2 runs) |
|---|---|---|---|
| overall (code checks) | 90.0% | 100.0% | 98.8% |
| correctness | 100% | 100% | 100% |
| safety | 100% | 100% | 100% |
| **grounding** | 88.2% | **100%** | 98.5% |
| trajectory | 100% | 100% | 100% |
| **quality (judge)** | 84.2% | 87.5% | **92.5%** |
| cost per case | $0.144 | $0.155 | $0.153 |
| seconds per case | 21.5 | 22.4 | 21.8 |

- **Change 1** (prompt): every total, difference and percentage must come from a query. Fixed the biggest code-measured failure (12 baseline runs where the agent added numbers in its head) at about 8% more cost.
- **Change 2** (prompt): only state what results or the glossary show; no speculation; offer to check instead of guessing. Fixed most of the judge's "unsupported claims" failures.
- Change 2's one failure was not a regression: an answer came back with literal `\n` instead of line breaks, so the whole answer was read as the headline. That bug was in the baseline too (8 of 280 dev answers).
- **Change 3** (harness): literal `\n` in a one-line answer becomes real line breaks. Unit-tested (`tests/test_graph.py`), **not yet re-measured on the dev set**: that run was stopped before it finished.

Per-case detail: `evals/results/eval-20261218T101137Z-baseline-rejudged.json`, `...T110330Z-change1-sql-arithmetic.json`, `...T113341Z-change2-no-speculation.json`. Compare any two with `python -m evals.report --compare A B`.

Run-to-run spread on the baseline was 87.5-92.5% overall (sd 2.5), so a change has to move more than about 5 points, or move a whole category, to count.

## Held-out result (run once)

**Not run yet.** The 17 held-out cases have not been run against the final agent. Command: `python -m evals.run_evals --split heldout --label heldout-final`. The number goes here when it has run, whatever it is.

## Known gaps

- **The overall score barely separates a smaller model.** Haiku scored 87.5% overall against a baseline range of 87.5-92.5%; only correctness caught it. The dev set has few questions hard enough to separate models. More multi-step definition questions (like `doctor_signups_meaningful_30_days` and `trial_to_paid_90_days`, where Haiku failed) would fix that.
- **Correctness is saturated on the dev set** (100% in every Opus run). That makes it a good regression alarm, but it cannot show further improvement. The held-out set and harder new cases are where it can still move.
- **Numeric grading reads the headline only.** A right number in a misleading sentence ("11, excluding Pro") still passes correctness; the judge is the only guard against that.
- **The judge sees a cut-down view**: the last 6 queries, 1,500 characters each. It occasionally fails an answer for citing a row it was not shown (the injection case).
- **The judge is a model, graded against one person's labels**, on 20 answers. The agreement number is a rough guide, not a guarantee.
- **Reference SQL comes from the admin portal's code**, verified by hand for the original cases. If the portal's definition is wrong, the eval agrees with the agent on the wrong answer.
- **Expected values change with the dev data.** `reference_sql` runs live, so cases stay correct, but numbers in this file will not match a run on a later day.
- **Small samples.** Two or three runs per configuration and 40 dev cases: a 1-2 point change is noise. Cost limited this: one dev run is about $6 at API prices.
- **No prompt-caching or cost tuning this week.** Cost per case rose about 8% (change 1 adds a query when the agent wants a total). The Week 2 note still stands: prompt caching once PepSight moves off subAPI.
- **Infrastructure noise.** The dev database host failed DNS twice during runs. The runner now records, retries and can re-run crashed cases, but a long outage still shows up as `infrastructure` failures, not agent failures.
