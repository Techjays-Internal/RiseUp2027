# E01 — Week-3 evals for Telltale's agent (the scanner)

- **Purpose:** Show with numbers how good the scanner agent is, where it fails, and how much it improved this week, meeting the playbook's week 3 (evals) for the agent itself. The sensor evals (M14, H01, H02) stay as the product evals.
- **Depends on:** M14, H02; soft on H03 (failure categories from H03-T01; scanner guards). E01 owns `evals/` (new agent suites), `fixtures/repos/extended/` (new golden repos), `EVALS.md` agent sections (through `make evals-doc`), `docs/agent/EVAL_DESIGN.md`. Scanner code changes for the improvement step (T05) are coordinated with H03 (H03 owns the scanner; E01 sends changes as small commits after H03 merges, or asks the orchestrator).
- **Design refs:** RiseUp playbook week 3; DECISIONS.md "RiseUp playbook alignment"; M14-D1..D25; D-17.

## Tasks

### - [x] E01-T01 — Eval design and dataset
**Subtasks**
- [x] `docs/agent/EVAL_DESIGN.md`: the 5 quality dimensions and why they matter to the user:
  - discovery recall/precision;
  - naming quality;
  - patch safety (tests still pass, no behaviour change);
  - instrumentation coverage;
  - efficiency (cost, latency, steps)
- [x] Grow the scanner golden set from 25 to **50+** repos, with edge and adversarial cases (prompt injection planted in repo files, odd layouts, async/multi-file, wrappers, empty repo). Claude drafts them through `telltale_core.llm`, the agent reviews them, cap **$4**, licences recorded
- [x] A dev / held-out split (for example 35 / 15), stratified by framework and difficulty; held-out never tuned on

**Test cases**
- [x] E01-T01-G1 ≥ 50 cases with labels; the split is recorded with hashes; the held-out has no overlap with dev
- [x] E01-T01-B1 A malformed golden case is rejected by the loader with a clear message

### - [x] E01-T02 — Graders
**Subtasks**
- [x] Code-based graders per dimension: exact/fuzzy endpoint match, manifest schema, required fields, tests-pass and behaviour-unchanged checks, coverage
- [x] The LLM-as-judge for naming with a written rubric (`docs/agent/JUDGE_RUBRIC.md`); measure agreement with the **user's hand labels** (`evals/naming_review.csv`, 20 rows) and record the number; iterate the rubric until agreement is acceptable (a target such as ±1 point on ≥ 80% of items, or Spearman ≥ 0.6); record each iteration — *built and tested; the agreement number is pending the user's labels (mandate 2026-12-14: report "pending: user labels" until the sheet is filled; iteration v1 recorded)*

**Test cases**
- [x] E01-T02-G1 Each code grader has a passing and a failing fixture
- [x] E01-T02-G2 The judge agreement is computed from the user's sheet and reported (or reported as pending if the sheet is empty)

### - [x] E01-T03 — Trajectory, variance, baseline
**Subtasks**
- [x] Trajectory checks from the scanner's self-traces:
  - the right nodes and tools are called;
  - in a sensible order;
  - no wasted steps (repeated identical calls, unnecessary fix-loop iterations);
  - retries counted
- [x] Run the dev set **3 times** (live naming); report the mean and spread per dimension
- [x] The baseline report: scores per dimension, cost and latency per run (average and p95)

**Test cases**
- [x] E01-T03-G1 A trajectory check flags a run with a repeated identical tool call
- [x] E01-T03-G2 The variance table shows 3 runs per dimension

### - [x] E01-T04 — Evals catch a weakened agent
**Subtasks**
- [x] Weakened scanner variants: a smaller or no LLM for naming (rules only), a disabled tool (the verify step skipped, or semgrep discovery off), a broken patch planner
- [x] Each variant's scores must drop on the affected dimensions; record the deltas

**Test cases**
- [x] E01-T04-G1 Every weakened variant scores lower on at least one dimension, and the suite fails if it doesn't

### - [x] E01-T05 — Improve with evidence
**Subtasks**
- [x] Pick the 2 biggest failure categories from the baseline (use H03-T01's categories)
- [x] One change at a time, re-running dev after each; regression check on categories that were passing; a before/after table for every change kept

**Test cases**
- [x] E01-T05-G1 The before/after table exists for each kept change, with no regression beyond tolerance

### - [x] E01-T06 — Held-out and report
**Subtasks**
- [x] Run held-out **once** (logged); report honestly
- [x] EVALS.md agent sections: what is measured and why, baseline vs final, the variance, weakened checks, judge agreement, known gaps
- [x] Update the deck's results slide and the demo script with the agent numbers (hand the numbers to the orchestrator) — *numbers handed over in the E01 final report; the deck and demo script are not E01's files*

**Test cases**
- [x] E01-T06-G1 The held-out log has exactly one E01 entry; `make evals-doc` regenerates the sections

## Module demo — `make demo-E01`
```
agent evals: 5 dimensions × dev(35) — baseline vs final | variance (3 runs) | weakened 3/3 drop | judge agreement x% | held-out once
```

## Acceptance
- [ ] Every week-3 playbook item is evidenced in EVALS.md / docs/agent and listed in docs/RISEUP.md — *evidenced in EVALS.md and docs/agent; the docs/RISEUP.md listing is W01's file: the item → evidence map is in the E01 final report for the orchestrator*
