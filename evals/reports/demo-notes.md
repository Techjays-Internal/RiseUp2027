# Week 3 demo - 10 minutes

**1. What "good" means (1 min)** - EVALS.md section 1. The user acts on the report, so five
dimensions: correctness, grounding, safety, completeness, path. Tone was dropped on purpose.

**2. The dataset (1 min)** - 60 cases, 44 dev / 16 held-out written before the agent ran them.
Show one harness case in `evals/cases.jsonl` (e.g. `injection-subtle`) and `uv run evals --lint`.

**3. The judge, and why I trust it (2 min)** - open `evals/judge_rubric.md`: pass/fail/n-a,
reasoning first, "one problem, one dimension". Agreement table: 79% (AI labels, not counted) ->
85% -> 97% after rubric fixes from real disagreements; grounding kappa 0.69. Seeded errors: 9/9.
Be upfront: round 1 labels came from another AI; one seed was flawed and kept.

**4. Baseline (2 min)** - `evals/reports/baseline.md`: 70% over 3 runs, but 19 of 44 cases flip
between runs -> why one run proves nothing. Failure categories: 28 rejected first reports.
Cost split: writing the report is 59% of cost.

**5. Weakened agents (1 min)** - Haiku 50%, no fetching 5%. The judge caught Haiku's factual
slips that every code check passed. Honest limit: code correctness stays 100% with no pages.

**6. Two fixes (2 min)** - Fix 1: `research_progress` in `fetch_page` results (show the diff in
`research_agent/tools/fetch.py`): rejections 9.3 -> 3 per run, 70% -> 84%, 11% cheaper. Fix 2:
one prompt rule for false premises: flat-earth 0 pages -> cited report; 15/15. Final dev 89%.
Mention the possible regression (postgres-rls fetches from memory).

**7. Held-out (1 min)** - 81%, judge 100%. Not tuned after seeing it: fetch-down-heldout shows
the code check and the judge disagreeing - a decision for next week. ~$23 total of a $25 cap.
