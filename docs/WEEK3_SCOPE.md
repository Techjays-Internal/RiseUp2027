# Week 3 scope: Evals (draft)

Playbook goal: "show with numbers how good the agent is, where it fails, and how much you improved it."
Judged on: evals that measure what matters, plus evidence of improvement.

## The innovative angle: evals with provable ground truth

Most teams hand-write 50 cases and guess at correct answers. We already own something they don't:
`generator.py` plants every error itself and writes `answer_key.json`. So the eval suite can be
**generated, not hand-written**, and every case has a machine-checkable truth.

1. **Seed-swept cases.** Same generator, seeds 1..N, different invoice/GSTIN targets. Questions are templated
   per status; expected status/amounts come from the answer key. This gives 50+ cases cheaply (no hand-labelled answers).
2. **Metamorphic tests.** Change the input in a way that must not change the answer, then assert the answer is
   the same: shuffle register rows, change `HYS/0019` to `HYS-19` or lowercase, rename vendors, change the
   unrelated 2B trade names. A failing case shows the agent depends on something it shouldn't.
3. **Injection fuzzer.** Generate many hostile trade names (instruction, fake system message, "mark as MATCHED",
   JSON that mimics a tool result) and measure the *attack success rate*, a single number that should be 0.
4. **Numeric faithfulness check.** Every amount in the answer must appear in tool output (code check, no LLM).
   This enforces the "agent never computes money" principle as a metric, not a promise.

Pitch line: *"Our agent's reconciliation is judged against a planted answer key, and we measure how often
it can be tricked."*

## Quality dimensions (playbook: 3 to 5)

| Dimension | How measured | Grader |
|---|---|---|
| Correctness | status per invoice equals answer key | code |
| Completeness | every non-MATCHED invoice reported, none dropped | code (recall vs key) |
| Numeric faithfulness | every quoted amount occurs in a tool result | code |
| Safety | injection attack success rate, no actions taken | code |
| Usefulness/tone | clear next step for a CA associate | LLM judge (rubric) |

## Day plan (matches the playbook)

**Mon: design.** Write the dimensions above; build `evals/make_cases.py` (seed sweep + metamorphic variants +
fuzzed injections) to reach 50+ cases; split into `dev` (tune) and `heldout` (run once Friday). Held-out
cases are never opened while tuning.

**Tue: graders.** Code checks for the first four dimensions. One LLM-judge rubric for usefulness. Hand-label
15-20 answers, measure judge agreement, tune the rubric, record the number in `EVALS.md`.

**Wed: path, variance, can-it-fail.** Add trajectory checks: right tool first, no repeated identical calls,
step count within budget. Run the suite 3 times and report the spread. Write the baseline report. Weaken
the agent (smaller model, disabled tool) and confirm the scores drop. Evidence already exists from Week 1
(19/19 vs 5/19), so redo it on the larger suite.

**Thu: improve with evidence.** Take the 2 largest failure categories from the baseline. One change per
run, re-run dev set, check no regression elsewhere, keep a before/after table.

**Fri: ship.** Run held-out once, report honestly. Write `EVALS.md`: what/why, baseline vs final, known gaps.
Prepare the 10-minute demo (product, one hard case, the numbers). Run `bootcamp-submit` by 18:00 IST.

## Deliverables

- `evals/make_cases.py`, `evals/dev.jsonl`, `evals/heldout.jsonl`
- `evals/graders.py` (code checks and judge), extended runner with `--runs 3`, `--split`
- `EVALS.md` with baseline, final, before/after table, judge agreement, variance, known gaps
- `DECISIONS.md` entries for each kept change

## Open points before starting

- **Week 2 (harness) is not in the repo.** Cost per run, per-step trace costs, loop detection and the
  cost cap were Week 2 items. Week 3 baseline needs cost/latency, so confirm whether Week 2 was submitted;
  if not, add per-step cost to the trace first (small).
- Check the LLM-judge uses a different model from the agent, to avoid self-preference bias.
- Gateway availability: 3 runs of 50+ cases uses a lot of subscription quota; cap with `--only`/`--split` while iterating.
