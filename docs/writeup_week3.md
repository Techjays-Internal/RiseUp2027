# Rise Up 2027 — Write-up, Week 3

**Name:** Agnes · **Team:** tj-dev · **Track:** Engineering · **Week:** 3
**Topic / blip:** Evals · project blip: Token-cost engineering / Model routing

## What I tried

I turned the **LLM Spend Auditor**'s eval into something that can say how good the agent is, where it
fails, and whether a change helps. I missed Mon–Tue, so the plan was compressed into Wed–Fri.

- **Design.** Golden set 27 → **55 cases**. Each case has one dimension (detection, scoping, clean,
  scale, safety) and a split: **40 dev, 15 held-out**. All 15 held-out cases are new and were run once.
- **Graders, code first.** Exact findings, savings within ±10%, tickets, expected stop outcome, plus:
  - **path checks** from each run's trace: inspected, priced, evidence before pricing, no repeats,
    ≤ 8 model calls;
  - **failure categories** in the playbook's terms: crashed, looped, gave_up, wrong_tool, bad_arguments,
    hallucinated, plus `ignored_scope` and `misjudged`;
  - an **LLM judge** for fix quality (matches, specific, grounded, safe), on a different model.
- **Variance**: the dev set 3 times. **Weakened agents** to prove the cases can fail. A **model swap**
  through the gateway. One **improvement attempt** decided on held-out.
- Week 2 feedback: explicit retry backoff with mocked-502 tests, caps justified by measured runs, a
  per-step cost table.

## What worked

- **Default agent: dev 120/120 over 3 passes, held-out 15/15.** Precision and recall 1.0, no false alarm,
  all savings within ±10%, every path check passed, **no flaky case**.
- **The detection cases are not trivially passable.** With `get_call_stats` and `scan_features`
  removed, the score fell to **11/40, detection 0/15** (gave_up 16, bad_arguments 14, hallucinated 14).
  Removing `get_call_stats` alone changed nothing: the agent switched to `scan_features`.
- **The held-out set earned its place.** Haiku tied Sonnet on dev (40/40) at **13× lower cost**, so I
  tried it as the default. On held-out it scored **13/15**: on two narrow questions ("should we turn on
  prompt caching?") it also reported a real waste of a type nobody asked about. The rule was fixed
  before the run (switch only if it matches Sonnet). **The default stays Sonnet.**
- **Caps now have reasons.** Over 120 runs: max 5 model calls (cap 12), max 64k tokens (cap 120k), max
  $0.154 (cap $0.25). None stopped a legitimate run.
- **Per-step cost.** Later model calls cost ~2.5× the first, because tool results stay in the context;
  input is 72% of the cost.
- **Explicit backoff** (`src/retry.py`): 0.5 → 1 → 2 s, ±10% jitter or Retry-After, 3 retries; 6 tests
  with mocked 502/429.
- **41 unit tests**, no gateway needed.

## What I'd reuse

- **A held-out set decided in advance, with a decision rule written before the run.** It turned a tie
  into a clear "no".
- **Failure categories from traces, not from reading answers.** The trace already has every tool call,
  argument and error; classifying from it is cheap and consistent.
- **Weaken the agent until the score falls.** If it doesn't fall, you've learned something about the
  agent (tool redundancy) or about the eval.
- **Ask the system instead of trusting a config comment.** See below.
- **Model-independent guardrail tests.** Test a budget with tokens, not dollars.

## What I'd warn others about

- **An assumption in a config file became three weeks of wrong numbers.** My price file said the default
  model was "Opus (assumed)". One request showed it's Sonnet, so every dollar estimate since Week 1 was
  2× too high. Pass rates and tokens were fine. Fixed, and noted in DECISIONS.
- **Your classifier can be wrong too.** It called Haiku's out-of-scope findings `hallucinated`; they were
  real wastes. Check a few failures by hand before trusting the category counts.
- **A test can depend on the model.** My budget case used a $0.01 cap; a whole Haiku run costs less, so
  it "failed". The agent was right, the test was wrong.
- **A human labelling task needs the rule on the sheet.** My first labelling pass was entered at random
  because the decision rule wasn't clear enough. That result is invalid and I didn't report it. The judge
  matched the generator's truth on 16/16, but there's no valid human-agreement number this week.
- **Hard to me is not hard to the model.** All 13 new dev cases I wrote to be hard passed. The dev set
  has hit its ceiling.

## Where is the documentation / Repo

Submitted with `bootcamp-submit` to `Techjays-Internal/RiseUp2027`, branch
`submissions/engineering/agnes-techjays/week-3`
(https://github.com/Techjays-Internal/RiseUp2027/tree/submissions/engineering/agnes-techjays/week-3).

- `EVALS.md`: dimensions, graders, all results, per-step cost, caps, gaps.
- `DECISIONS.md`: dated entries for each step, including the corrections.
- `README.md`: how to run the evals (`--split`, `--repeat`, `--model`, `--weaken`) and the judge.

## What I'll demo

1. **Audit tab** in the web UI: a live question, steps in plain English, findings with fixes.
2. A **hard case**: injection + multi-waste.
3. **Eval results tab**: 120/120 dev, 15/15 held-out, pass rate by dimension, and 11/40 with the signal
   tools removed, with each failure's category.
4. **The Haiku decision**: tie on dev, 13/15 on held-out, so the cheaper model wasn't shipped.
