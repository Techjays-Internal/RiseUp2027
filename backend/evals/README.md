# Coverage Agent evals

A labeled eval dataset + harness for the Territory Coverage Agent, separate
from `tests/` (which proves the pipeline *runs*; this proves the *decisions*
are correct). Runs against its own isolated `data/coverage_eval.db` — never
touches the demo dataset.

## Dataset (`cases.py` + `fixtures.py`)

8 hand-crafted scenarios, each built so the correct answer follows
deterministically from the scoring formula in `app/coverage/shortlist.py`,
not from guessing at random data:

| Case | Tests |
|---|---|
| `clear_winner` | One candidate dominates every dimension |
| `tie_break_by_assessment` | Identical core scores, only assessment score differs |
| `cross_region_only_candidate` | Sole candidate, cross-region penalty applied correctly |
| `no_eligible_candidates` | Empty shortlist → hold, LLM never called |
| `load_preference` | Identical except workload — less-busy candidate must win |
| `performance_preference` | Identical except 6-month rating — stronger performer must win |
| `hold_on_low_confidence` | `decide()`'s hold threshold itself, via a controlled low-confidence input |
| `recommend_on_high_confidence` | `decide()`'s recommend threshold itself |

## Run it

```sh
python -m evals.run_evals                       # offline, mocked LLM — runs anywhere
python -m evals.run_evals --live                 # real OpenAI call (needs OPENAI_API_KEY)
python -m evals.run_evals --json results.json    # also write a machine-readable report
```

Exit code is `0` only if every case passes — wire it into CI as a gate.

## Reading the modes

- **Mocked mode** checks two things per case, independent of the LLM: (1) is
  the deterministic shortlist order exactly right, and (2) does `decide()`
  route to the correct recommend/hold outcome given a controlled confidence?
  This is what's safe to run anywhere, including sandboxes that block
  outbound LLM calls.
- **`--live` mode** replaces the canned response with a real OpenAI call for
  every ranking-quality case (not `hold_on_low_confidence`, which tests our
  own threshold logic against a contrived input, not the model) — this is
  the genuine "does the model agree with the deterministically correct
  answer" score. If the live call fails (bad/missing key, blocked network),
  the harness detects the fallback path engaged and reports that case as
  **FAILED with an explicit "live call did not succeed" note** — it does not
  let a fallback-produced correct answer masquerade as a real model pass.
