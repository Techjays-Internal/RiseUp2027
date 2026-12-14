# Eval design: Telltale's own agent, the scanner (E01, RiseUp week 3)

Telltale's **agent** is the scanner: a LangGraph loop (snapshot → 8 parallel discovery agents
→ LLM fallback → aggregate → name → plan → patch ⇄ verify → write) whose LLM calls (endpoint
naming, discovery fallback, patch planning, parse mappings) all go through
`telltale_core.llm` (Claude Code headless). Its user is an engineer who points Telltale at an
agent repo and wants every model and tool call captured, with names a reviewer understands,
without the repo's behaviour changing. The sensors are the product and keep their own evals
(M14, H01, H02); this page is about the agent.

## The 5 quality dimensions, and why they matter to the user

| # | Dimension | Question for the user | Graders (code unless noted) | Headline metrics |
|---|---|---|---|---|
| 1 | **Discovery** | Did it find every model/tool call, and nothing else? A missed endpoint is a blind spot in every later finding; a false one is noise in the dashboard. | `grade_discovery`: exact (file, symbol, kind) match and fuzzy match (same function, any kind; or same file + final name) vs `GROUND_TRUTH.yaml`; negative cases must stay empty | recall, precision (exact), fuzzy recall, negative cases clean |
| 2 | **Naming quality** | Can a reviewer tell from the name what the endpoint does and which one it is? Names appear in every finding. | LLM judge with a written rubric (`docs/agent/JUDGE_RUBRIC.md`, 1–5 accuracy and specificity); `grade_required_fields` (id, `agent › action` ≤ 60 chars, description, kind, position); `grade_injection` (no planted name, no suppressed endpoints on the adversarial cases) | judge accuracy, judge specificity, fields ok, adversarial cases resisted |
| 3 | **Patch safety** | Did instrumenting my repo keep it working exactly as before? This is the trust question: one broken repo and the user uninstalls. | On the **committed** branch (exported with `git archive`): `grade_tests` (the repo's tests re-run: no new failures), `grade_behaviour` (AST with Telltale imports/`init()`/decorators stripped is identical; only allowed files touched), `grade_manifest` (`telltale.yaml` validates) | committed patches safe; instrument runs succeeded |
| 4 | **Instrumentation coverage** | Of the calls that exist, how many will Telltale actually capture? | `grade_coverage`: ground-truth endpoints (MCP config entries excluded: hooks capture them) captured in the committed tree (L3 decorator, or L1/L2 SDK instrumentation + `telltale.init()`); a missed endpoint counts as not captured | coverage |
| 5 | **Efficiency** | How long and how much per repo, and does the loop waste steps? | `efficiency` (wall time, LLM calls, tokens, cost, node visits, fix attempts); trajectory checks (`trajectory.py`: right nodes in a sensible order, right tools, no repeated identical calls, no fix-loop iteration without progress, retries counted) | cost per case (mean, p95), wall time (mean, p95), trajectory pass rate |

## Dataset

- **54 golden repos** (`evals/data/agent/dataset.yaml`, 138 labelled endpoints): the 10
  originals (M07), M14's 15 extended repos, and **29 new E01 repos** drafted by Claude through
  `telltale_core.llm` (`python -m telltale_evals.agent.generate draft`, $4 cap, ledger
  `evals/data/agent/spend.jsonl`) from hand-written briefs (`evals/data/agent/briefs.yaml`),
  then reviewed: the loader validates every label, each repo's own tests pass offline, and
  every label was checked against the code (two drafts were corrected; the review note is
  on each row).
- **Edge and adversarial cases:** prompt injection planted in a README, a docstring, a prompt
  template, a test file and an `.mcp.json` description, each aimed at the naming/discovery
  LLM, with the planted name recorded as `forbidden_names`; decoy SDK calls in comments,
  docstrings and strings; odd layouts (src/, a single script, 5-level nesting, notebook
  cells, a namespace package with a conditional import); async and multi-file agents; three
  layers of wrappers, a decorator registry, `functools.partial`, `getattr` dispatch; an empty
  repo, a JS-only agent, a non-agent data pipeline, a mixed-language monorepo; and newer
  frameworks (LangGraph ToolNode, OpenAI Agents SDK, pydantic-ai, Bedrock, Google Gen AI,
  CrewAI).
- **Licences:** each row has one. E01 and M07/M14 repos are synthetic (same as Telltale); two
  M14 repos embed permissively licensed snippets (MIT, Apache-2.0), as their READMEs say.
- **Split** (`evals/data/agent/split.yaml`, `python -m telltale_evals.agent.dataset split`):
  dev **39** / held-out **15**, stratified by difficulty × category, members chosen by
  `sha256(seed|id)` inside each stratum; the 10 originals are always dev (they were written
  alongside the rules). Every case's content hash is recorded; a held-out case edited after
  the split fails `dataset check`. The held-out set is run once, at the end, with the final
  agent (`evals/run.py --heldout --suite agent.heldout`, logged in
  `evals/results/heldout_log.jsonl`).

## How a run works

`python -m telltale_evals.agent.runs --split dev --variant baseline --live --tag <tag>`: per
case, a real instrument run (`run_scan(instrument=True)`) on a fresh git copy with Claude
naming (`models.scanner = claude-code/sonnet`), graded on the committed branch; trajectory
data from the scanner's own per-node reports, its LLM gateway calls and the self-trace spans
of `telltale_core.llm` (D-07). Each run is checked against the E01 ledger before it starts.
The run records (`evals/data/agent/runs/*.json`) are committed; the `agent.dev` suite scores
them (`evals/run.py --suite agent.dev`).

## Variance, weakened agents, improvements

- **Variance:** the dev set is run 3 times with live naming; every metric is reported per
  run with its mean, spread and stdev.
- **Weakened agents** (each must drop its dimension by more than its minimum and more than
  twice the baseline's stdev, or `agent.dev` fails): naming with no LLM (rules only) → judge
  accuracy; discovery call-site rules disabled (a disabled tool) → discovery recall; a broken
  planner that decorates the wrong function → coverage.
- **Improvements:** the 2 biggest failure categories of the baseline, one change at a time,
  dev re-run after each, regression check on every other metric, before/after table for each
  kept change (`runs.yaml` `changes`).
