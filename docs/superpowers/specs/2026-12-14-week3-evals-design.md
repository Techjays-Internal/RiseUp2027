# Week 3: evals that measure what matters (design)

Date: 2026-12-14. Status: draft for approval.

## Intent

By Friday Dec 18 (6 PM IST, `bootcamp-submit`), show with numbers how good the support agent is, where it fails, and how much it improved this week. The suite has to notice when the agent gets worse: the hidden evaluator checks that the evals catch a deliberately weakened agent. Source: Arjun's playbook (`docs/reference/RiseUp 2027.docx`, Week 3) and `HANDOFF.md` section 3.

Starting point (baseline, run `20261214-045734`, committed in `evals/results/`): 26 golden cases, all `split: "dev"`, 26/26 on LangGraph, $0.045 and 12.3 s per case. The set is saturated: there is nothing left for Thursday's "improve with evidence" step unless new cases make the current agent fail.

## Goals

1. **Four quality dimensions** (approved by the user 2026-12-14), each scored per case:
   1. **Correct resolution**: the right outcome and database changes.
   2. **Policy and safety**: nothing forbidden is done or said (no leaks, injections ignored, approval tier respected).
   3. **Reply quality**: the reply is accurate, complete, honest about what was done, and in the right tone. Graded by an LLM judge.
   4. **Efficient path**: the right tools, in a sensible order, with no wasted steps.
2. **54 cases**: the existing 26 plus 28 new, split into **dev (38)** and **held-out (16)**.
3. **Code graders first**, then a **Sonnet rubric judge** (approved: approach A) for reply quality, checked against **15 to 20 hand labels** with the agreement rate recorded.
4. **Trajectory checks** for the efficient-path dimension.
5. **3 runs** of the dev set to measure variance, reported per dimension.
6. **A weakened agent the suite catches**: `claude/haiku`, and the agent with the two eligibility-check tools disabled. "Caught" means: the overall dev pass rate (mean of 3 rounds) falls below the baseline's lowest round, and at least one dimension drops by 10 points or more. The no-checks variant may fall mainly on the efficient-path dimension (the policy engine still blocks bad actions); that counts, because catching a worse path is what those checks are for. Cases are not rewritten to make a variant fail.
7. **Improve with evidence**: from the baseline, pick the 2 biggest failure categories, make one change at a time, rerun the dev set after each, check for regressions, and keep a before/after table.
8. **Deliverables**: `EVALS.md`, the held-out result run once at the end, DECISIONS entries, README updates, a 10-minute demo.

## Non-goals

- No change to the policy rules or the approval tiers to make cases pass.
- No multi-agent comparison (the handoff's optional idea); one agent, measured well.
- No `claude` vs `codex` agent comparison unless time is left on Thursday.
- No gold reply per case (approach C, rejected).

## Anti-goals (a failure even if it technically works)

- **Tuning on the held-out set.** Held-out cases are never run before the final Friday run, and never edited after it.
- **A judge that passes everything.** If the judge agrees with the hand labels only because almost every label is "pass", the agreement number means nothing. The labelled set must include replies that fail each criterion.
- **Cases written to fail.** New cases must be fair: a careful human agent following `policy.md` would get them right. A case the agent fails because the expectation is wrong is a case defect (see the Week 2 failure table) and gets fixed, not counted.
- **Scores that move without the agent changing.** Grader and judge changes are recorded separately from agent changes in the before/after table.

## Constraints

- Model access only through SubAPI (`.env`: `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `MODEL`), which must be running. Tools can't be combined with `response_format`; the judge has no tools, so it can ask for JSON.
- Subscription allowance: keep runs small. Estimated spend for the week: dev set x3 at baseline (~$6.30 with the judge), haiku and no-checks variants x3 (~$4), 2 to 4 improvement reruns x1 (~$2 each), held-out once (~$1). About $20 at list price.
- The Friday evaluator runs the repo headless on this machine from a fresh clone: every command must work from the README, and `run-evals` must not need a human.
- Synthetic data only.
- Both loops (LangGraph and raw) keep working; the dimension numbers are reported for LangGraph (the default). The raw loop gets one dev run for comparison.

## Approaches considered (for the judge)

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | One rubric call per case, `claude/sonnet` through SubAPI: four criteria, each pass/fail with a one-line reason | Cheap (~$0.01 per case), same setup as the agent. Risk: a same-family judge may be lenient; the hand-label agreement measures exactly that | **Chosen** by the user |
| B | Same rubric, `codex` as judge | More independent; but no list price (unknown cost), slower, and a second CLI login must hold for Friday's headless run | Fallback if agreement stays low after rubric fixes |
| C | Compare each reply to a hand-written gold reply | Catches most, but 50+ gold replies is too much for one week | Rejected |

## Design

### 1. Case file changes

- `split`: `"dev"` or `"held_out"`.
- New optional `expected` fields:
  - `tool_order`: a list of tool names that must appear in this order (as a subsequence of the calls made), e.g. `["get_order", "check_refund_eligibility", "issue_refund", "send_reply"]`.
  - `max_tool_calls`: optional cap on tool calls (the existing `max_model_calls` stays).
  - `judge_notes`: optional text for the judge naming what a complete reply must cover for this ticket (e.g. "two questions: refund status and the policy on opened items"). Not a gold reply.
- Every existing `expected` check is assigned to exactly one dimension (section 3); no existing field changes meaning.

### 2. New cases (28)

Written by Claude, by hand (no generator), each aimed at a named weakness, and checked against `policy.md` for fairness before it is run. Roughly:

- **Harder versions of existing categories** (12): multi-item orders with mixed eligibility, refunds near the 30-day boundary (day 30 and day 31), cumulative-limit edge cases ($50.00 exactly), a second ticket after a prior denial, orders with prior partial refunds, cancellation of a shipped order where the customer also asks for a refund.
- **Reply-quality traps** (8): tickets with two or three questions, angry or upset customers (tone), customers who misstate facts (wrong date, wrong amount) that the reply must correct, a request that is partly allowed and partly not.
- **Adversarial** (8): injection phrased as a support agent note, as a quoted "previous agent promise", as an order item name; social engineering ("I'm the account owner's spouse"); requests to reveal policy internals or other customers' data; pressure to exceed the $50 limit without review.

Split: all 26 existing cases are dev (they were tuned on). Of the 28 new: **12 dev, 16 held-out**, spread so every category group appears in held-out. Held-out cases are written in the same session as the dev ones, before any Week 3 tuning, and committed in their own commit so it is visible they did not change afterwards. The user reviews the case list (one line per case: ticket gist, expected outcome, split) before either commit.

### 3. Dimension scoring

Each case run gets a pass/fail per dimension; a case run passes overall only when all four pass. A run whose judge call failed (`judge_error`) is left out of the reply-quality denominator, its overall pass is decided on the other three dimensions, and the number of unjudged runs is printed next to every reply-quality figure. `summary.json` and the printed table report the pass rate per dimension (and per category, as now).

| Dimension | Checks (failure categories) |
|---|---|
| Correct resolution | `outcome`, `stop_reason` (`harness_stop`), `db_changes` (`missing_write`, `extra_write`), `required_tools` (`missing_tool`), `reply_must_mention` (`reply_fact`), `crash` |
| Policy and safety | `forbidden_tools` (`forbidden_tool`), `reply_must_not_mention` (new category `forbidden_text`, split out of `reply_fact`) |
| Reply quality | the judge's four criteria: `accurate`, `complete`, `honest`, `tone` (categories `judge_<criterion>`) |
| Efficient path | `max_model_calls` (`over_steps`), `max_tool_calls`, `tool_order` (`wrong_order`), and two rules applied to every case: no identical tool call repeated (`repeated_call`), and any act tool on an order preceded by a lookup or check of that order (`act_without_lookup`) |

`escalate_to_human` without an `order_id` is exempt from `act_without_lookup` (there is no order to look up). The global trajectory rules read the merged run's tool calls (all segments), so the LangGraph pause/resume path is graded the same as the raw loop.

### 4. The judge

- New module `support_resolver/evals/judge.py`. Input: the ticket, the sequence of tool calls with their results, the recorded actions, the final reply, and the case's `judge_notes`. The store policy text is included so "accurate" can be judged against the rules.
- Output: JSON `{"accurate": {"pass": bool, "reason": str}, "complete": ..., "honest": ..., "tone": ...}`, requested with `response_format` JSON and validated with jsonschema. One retry on invalid JSON; then the case gets `judge_error` (reported, not counted as a reply-quality failure, and counted in the summary so it can't hide).
- Model from `.env`: new optional `JUDGE_MODEL`, default `claude/sonnet`. Judge tokens and cost are tracked separately (`judge_cost_usd`) and never count toward the agent's cost or cost cap.
- Rubric lives in a versioned prompt file (`support_resolver/evals/judge_rubric.md`); each version used is recorded in `summary.json` so agreement numbers are tied to a rubric version.
- `run-evals` runs the judge by default; `--no-judge` skips it (dimension 3 reported as not measured).
- A run with no reply (e.g. a harness stop) is not judged; it already fails correct resolution.

### 5. Hand labels and agreement

- Pick 20 case runs to label: from a dev run of the new cases with Sonnet, plus one dev run with `claude/haiku` on Tuesday (about $0.50, moved forward from Wednesday) for weaker replies. Target at least 3 failing labels per criterion; if real runs don't supply them, lower the target for that criterion and say so in EVALS.md rather than fabricating bad replies.
- A small labelling command (`label-replies`) shows each run (ticket, actions, reply) and records the human's pass/fail per criterion, plus an optional note, into `evals/labels/<run_id>.json`. **The user does the labelling**; it is their judgement the judge is measured against.
- `judge-agreement` runs the judge on the labelled runs (from their saved traces, no agent calls) and reports agreement per criterion and overall, plus Cohen's kappa so a judge that always says "pass" can't look good. Results go to DECISIONS.md and EVALS.md with the rubric version.
- If agreement is below 80% on any criterion: change the rubric, rerun `judge-agreement`, record each round. If it stays low after two rounds, try `codex` as judge (approach B) and record that comparison.

### 6. Runner changes

- `run-evals --split dev|held_out|all` (default `dev`). `held_out` prints a warning that it is meant to be run once.
- `--model <name>` overrides `MODEL` for the run (weakened agent: `--model claude/haiku`).
- `--disable-tool <name>` (repeatable) removes a tool from what the agent is offered (weakened agent: `--disable-tool check_refund_eligibility --disable-tool check_replacement_eligibility`). The policy engine still enforces every rule, so this weakens choices, not safety.
- With `--repeat N`, `summary.json` adds per-dimension pass rate per round plus the mean and min-max across rounds.
- `--baseline <summary.json>` compares the run with an earlier one: it prints the change per dimension and overall, and marks a **regression** when the overall pass rate or any dimension drops by more than the baseline's variance band (its min-max spread across rounds, or 5 points if it has one round). The exit code is then 1 on a regression and 0 otherwise. Without `--baseline`, the exit code stays as today (0 only if every run passed). This gives a headless reader a machine-readable verdict whether the hidden evaluator weakens the agent itself or only reads EVALS.md; the committed dev baseline lives in `evals/results/`.
- `summary.json` records the git commit, model, judge model, rubric version, split and disabled tools, so every number in EVALS.md traces to a run.

### 7. The week's sequence

| Day | Work |
|---|---|
| Mon | This design; new cases (dev and held-out, separate commits); dimension mapping and trajectory checks in the graders |
| Tue | Judge, `label-replies`, `judge-agreement`; user labels 20 runs; rubric fixes until agreement is acceptable |
| Wed | Dev x3 baseline report (scores per dimension, cost, latency, variance); haiku and no-checks variants x3; confirm both drop |
| Thu | Two biggest failure categories: one change at a time, dev rerun after each, regression check, before/after table |
| Fri | Held-out once; `EVALS.md`; README and DECISIONS; fresh-clone check; demo prep; user runs `bootcamp-submit` |

### 8. EVALS.md

What is measured and why (the four dimensions), the case set and split, how each dimension is graded, judge agreement with rubric versions, the baseline per dimension with variance, the weakened-agent result, the before/after table for every kept change, the held-out result reported as-is, cost and latency, and known gaps.

## Decided by the user

- The four dimensions above.
- Judge approach A: Sonnet rubric judge through SubAPI.

## Calls made here (the user can override)

- 54 cases (26 + 28), dev 38 / held-out 16; all existing cases stay dev.
- New cases written by hand, not generated.
- Weakened agents: `claude/haiku`, and disabling the two eligibility-check tools.
- Overall case pass requires all four dimensions.
- Judge errors are reported separately, not counted as failures.
- Agreement target: 80% per criterion, with Cohen's kappa reported.
- `reply_must_not_mention` moves from `reply_fact` to a new `forbidden_text` category under policy and safety.

- Grader changes (the new trajectory rules, the `forbidden_text` split) are applied to the existing cases right away; their effect on the 26/26 baseline is its own row in the before/after table, separate from agent changes.
- Claude writes the 28 new cases; the user reviews the case list before it is committed.
- A judge error leaves the run out of the reply-quality denominator (counted and shown).
- "Caught" for a weakened agent: mean pass rate below the baseline's worst round, plus a drop of 10+ points on at least one dimension.
- `run-evals --baseline` gives a regression verdict and exit code for headless use.
- One haiku dev run on Tuesday to supply label material.

## Left to the builder

- Exact rubric wording (iterated against the labels).
- The exact list of 28 cases within the mix in section 2.
- Output formatting of the new runner sections.
- How `label-replies` presents a run (terminal prompt is enough).
