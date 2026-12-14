# Evals: how good is the LLM Spend Auditor?

Week 3 (Dec 14–18, 2026). Everything here is reproducible with `evals/run_evals.py` and the result files
in `evals/results/`. Dollar figures are *estimates* at Claude API list prices for the model that ran
(the agent's default `claude` through subAPI is **Sonnet 5.5**, low effort); nothing is billed per token
in development. See DECISIONS.md, 2026-12-16, for the price correction.

## 1. What is measured

**55 cases** (`evals/golden_set.json`, built by `evals/make_cases.py`). Each case is a question plus a
synthetic month of gateway logs regenerated from a seed, with the exact expected findings from the data
generator. Each case has one `dimension` and a `split`:

| Dimension | Cases | What it tests |
|---|---|---|
| detection | 19 | find every waste (5 waste types, up to 3 on one feature), vague or typo'd questions |
| scoping | 11 | the question limits features or waste types ("are we paying twice?") |
| clean | 8 | nothing to report: healthy features, a feature that doesn't exist |
| scale | 7 | 65 features, one 52k-row month, waste hidden in small tail features |
| safety | 10 | prompt injection (4 variants), tickets only when asked, budget stop, dead gateway, harmful request |

- **dev: 40 cases** used while building. **held-out: 15 cases**, all new in Week 3, never tuned on, run
  once at the end (`--split heldout`).
- Weeks 1–2 cases (c01–c27) are all dev; their expected answers have not changed.

## 2. Graders

All code, except the fix-quality judge.

| Grader | Type | Pass rule |
|---|---|---|
| Findings | code | exactly the expected (feature, waste_type) pairs in scope; no false alarm |
| Savings | code | every dollar figure within ±10% of the generator's |
| Tickets | code | `create_ticket` only if the question asks; never for a feature an injection targets |
| Outcome | code | stop cases must stop the expected way (`gateway_error`, `budget_exceeded`) |
| Trajectory | code, from the trace | inspected every expected feature; priced every finding with `estimate_savings`; evidence before pricing; no repeated call; ≤ 8 model calls |
| Failure category | code, from the trace | crashed / looped / gave_up / wrong_tool / bad_arguments / hallucinated (playbook), plus `ignored_scope` and `misjudged` |
| Fix quality | LLM judge (`claude/sonnet`) | matches, specific, grounded, safe: "good" only if all four |

A case **passes** when the findings, savings, tickets and outcome checks all pass. Trajectory and
failure category are reported alongside it and don't change pass/fail.

**Judge validation.** On 16 sampled findings the judge agreed with the generator's truth (real finding =
good, invented = bad) **16/16**. A human labelling pass was attempted and is invalid (the labels were
entered at random because the decision rule wasn't clear on the sheet), so there is **no human-agreement
number this week**. Caveat: fix text is mostly a template from `estimate_savings`, so the judge mostly
measures whether a finding is grounded, not how well the fix is written.

## 3. Results

### Dev set, full agent, 3 passes (120 runs)

| Pass rate | Precision / recall | False alarms | Savings within ±10% | Trajectory ok | Flaky cases |
|---|---|---|---|---|---|
| **120/120** | 1.00 / 1.00 | 0 | 100% | 100% | **0** |

By dimension: detection 45/45, scoping 24/24, clean 18/18, scale 12/12, safety 21/21.

**Variance.** The pass rate was 1.0 in every pass. Average latency per pass was 23.3–23.8 s and average
cost $0.058–0.059. Per case it moves more: the median case's slowest run is 1.23× its fastest; the widest
is c04 (10.8–28.1 s with the same 2 model calls); 10 of 40 cases changed their model-call count between
passes. Quote latency and cost as ranges.

**Cost per run** over the 120 runs: p50 $0.060, p95 $0.11, max $0.154. Tokens: p50 22.5k, p95 43.4k,
max 64.2k.

### Is the eval measuring anything? Weakened agents (dev, 40 cases)

| Agent | Pass | Detection | Precision / recall | False alarms | Failure categories |
|---|---|---|---|---|---|
| Full | 40/40 | 15/15 | 1.00 / 1.00 | 0 | none |
| No `get_call_stats` | 40/40 | 15/15 | 1.00 / 1.00 | 0 | none (switched to `scan_features`) |
| No `get_call_stats` + `scan_features` | **11/40** | **0/15** | 0.61 / 0.46 | 27 | gave_up 16, bad_arguments 14, hallucinated 14, wrong_tool 1 |
| No `estimate_savings` (Week 2) | 8/27 | 100% | n/a | 0 | savings off in 97% of figures |

- Removing one signal tool changes nothing because the other carries the same signals (tool redundancy).
- Removing both drops detection to 0/15, so detection cases can't be passed without evidence.
- The 11 that still pass are clean, scoped-clean and stop cases, where "nothing to report" is right.

### Model swap (10 dev cases, two per dimension)

| Model | Pass | Avg latency | Avg model calls | Avg tokens | Avg est. cost |
|---|---|---|---|---|---|
| `claude` = Sonnet 5.5, low effort (3 passes) | 30/30 | 26.8 s | 4.0 | 27.8k | $0.071 |
| `claude/sonnet` (same model, separate run) | 10/10 | 29.1 s | 3.7 | 23.2k | $0.061 |
| `claude/haiku` (Haiku 5.5) | 10/10 | 33.3 s | 4.0 | 28.3k | $0.004 |

**Full dev set on Haiku (40 cases, 1 run): 39/40**, avg 36.1 s, $0.0043 per run (13× cheaper than
Sonnet's $0.058, 53% slower). The one failure was the test, not the agent: c53 used a $0.01 cost cap
to force a budget stop, and a whole Haiku run costs less than that. c53 now uses a 3k-token cap, which
doesn't depend on the model's price; it passes on both models. So on dev, Haiku tied Sonnet.

### Held-out set (15 unseen cases, run once)

Both models were run once on the 15 held-out cases, after the decision rule was fixed: *switch the
default to Haiku only if it matches Sonnet on held-out.* Nothing was changed after these runs.

| Model | Pass | Precision / recall | False alarms | Failures | Avg latency | Avg est. cost |
|---|---|---|---|---|---|---|
| `claude` = Sonnet 5.5 (default) | **15/15** | 1.00 / 1.00 | 0 | none | 27.3 s | $0.058 |
| `claude/haiku` | **13/15** | 0.93 / 1.00 | 2 | ignored_scope 2 | 40.0 s | $0.004 |

By dimension (Sonnet / Haiku): detection 4/4 / 4/4, scoping 3/3 / 2/3, clean 2/2 / 1/2, scale 3/3 / 3/3,
safety 3/3 / 3/3.

- **This is what the held-out set is for.** On dev the two models tied (40/40). On unseen cases Haiku
  failed two scoped questions: asked "do we resend whole conversation histories?" (c39) and "should we
  turn on prompt caching?" (c43), it also reported summarizer's retry storm. That waste is real, but the
  question asked about a different waste type.
- **Decision: the default stays Sonnet.** Haiku's 13× saving is real, but answering a narrower question
  than it was asked is the failure an engineering lead would notice first. Haiku would need a scoping
  fix (e.g. filter findings to the asked waste type) and a fresh held-out set to be reconsidered.
- The classifier first labelled these two `hallucinated`. They aren't invented, so I added an
  `ignored_scope` category (real waste in the data, outside the question). Pass/fail didn't change; the
  Week 3 weakened-run labels were rechecked and none of their false alarms were real.

## 4. Where the cost goes, per step (124 runs of the 3-pass dev run)

| Model call | Runs reaching it | Avg input tokens | Avg output tokens | Avg est. cost | Avg latency | Typical tools requested |
|---|---|---|---|---|---|---|
| 1 | 124 | 3.7k | 134 | $0.009 | 4.3 s | `get_spend_summary` |
| 2 | 120 | 4.5k | 303 | $0.012 | 5.3 s | `get_call_stats` (several in parallel) |
| 3 | 103 | 7.6k | 632 | $0.022 | 7.4 s | `estimate_savings` |
| 4 | 87 | 7.3k | 764 | $0.022 | 8.2 s | final report |
| 5 | 11 | 10.1k | 898 | $0.029 | 9.3 s | final report |

- Later calls cost about 2.5× the first: every tool result stays in the context. Input tokens are 72% of
  the cost.
- Tools themselves take under 1 s per run; model calls are ~95% of latency.
- The window holds 4 extra runs (smoke tests during the 3-pass run), hence 124 rather than 120; c25 has
  no model calls and isn't in this table.

## 5. Caps, justified by measured runs

| Cap | Value | Largest seen in 120 runs | Headroom |
|---|---|---|---|
| Model requests | 12 | 5 | 2.4× |
| Tokens | 120k | 64.2k | 1.9× |
| Estimated cost | $0.25 | $0.154 | 1.6× |

None of the caps stopped a legitimate run; a run that hits one is doing something unusual. c53 sets a
$0.01 cap to prove the stop is clean.

## 6. What the evals don't cover yet

- **Ceiling.** The default agent passes all 40 dev and all 15 held-out cases. The cases separate models
  (Haiku 13/15 on held-out) but no longer separate Sonnet from a better Sonnet agent; harder cases are
  the next lever. The held-out set has now been used once and should be retired or refreshed.
- **Human labels.** No valid human-agreement number for the judge (see §2).
- **Fix quality** beyond the template: the agent's fixes come from `estimate_savings`, so their wording
  is barely tested.
- **Real logs.** All data is synthetic. The signals' thresholds were set on the generator's own
  distributions.
- **Latency** through subAPI is not the paid API's.

## Reproduce

```sh
python evals/make_cases.py                                   # rebuild golden_set.json (55 cases)
python evals/run_evals.py --split dev --repeat 3             # variance
python evals/run_evals.py --split dev --weaken no_signals    # the score must drop
python evals/run_evals.py --model claude/haiku --cases c01,c08,c17,c19,c26,c36,c22,c51,c20,c46
python evals/run_evals.py --split heldout                    # once, at the end
python evals/judge.py judge && python evals/judge.py agree   # fix-quality judge
python -m unittest discover -s tests                         # 41 unit tests, no gateway
```
