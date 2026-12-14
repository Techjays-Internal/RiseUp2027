# RiseUp 2027 evidence map

Every item of the RiseUp 2027 Engineering 3-week playbook (frameworks → harness → evals) is
listed here, with its status and the file or command that shows it. Paths are from the repo root.

**What is graded.** The grader evaluates the participant's **agent**. Telltale's own agent is
the **scanner**: `scanner/src/telltale_scanner/graph.py`, a LangGraph loop (snapshot → discover
→ name → plan → patch ⇄ verify → write). Its LLM steps run Claude Code headless through
`core/src/telltale_core/llm.py` (DECISIONS.md D-07). The 7 sensors are the product the agent
installs. They have their own evals in `EVALS.md`.

**Status values:**

- **done:** the evidence exists on `main` now.
- **in progress (H03)** or **(E01):** (historical marker; all rows are now done) a module running in parallel this week. The evidence
  named in *italics* is planned, from the module's plan file, and does not exist yet. The
  orchestrator updates the row when the module merges.
- **N/A:** with a reason.

Week-2 rows follow the week-2 grading criteria (`w2-*` IDs in the week-2 receipt). Week-3 rows
follow `docs/plan/E01-agent-evals.md`.

## Project expectations

| # | Item | Status | Evidence |
|---|---|---|---|
| P1 | Keys in `.env`, never in code | done | `.gitignore` ignores `.env` and `.env.*`; the template is `.env.example`; pre-commit refuses `.env` files (`scripts/check_no_env.py`) and runs gitleaks (`.pre-commit-config.yaml`); test secrets are fake canaries in real formats (`fixtures/canary/secrets.yaml`); Telltale's own LLM calls use the Claude Code login, so no key is needed (D-07); `make up` writes a random local proxy key into `.env` |
| P2 | Runnable from the README (facilitators re-run top submissions from it, D-23) | done | [README Quick start](../README.md#quick-start); every shell block in the README carries a run, skip or serve marker, checked by `bash scripts/readme_check.sh --static`; `scripts/readme_check.sh` runs them in a fresh clone |
| P3 | Decisions recorded with dates, reasons and alternatives | done | [`DECISIONS.md`](../DECISIONS.md) |

## Week 1: frameworks and the raw loop

| # | Item | Status | Evidence |
|---|---|---|---|
| 1.1 | One-page problem statement: who the user is, the task, what "done" looks like (measurable) | done | [README: Who it's for](../README.md#who-its-for) (users, task, per-run and overall "done" with targets from `EVALS.md`); [README: The problem](../README.md#the-problem) |
| 1.2 | Why it needs an agent and not a single LLM call | done | [README: Why an agent](../README.md#why-an-agent) |
| 1.3 | 5 example inputs with the expected behaviour for each | done | [README: Example inputs](../README.md#example-inputs) (4 golden repos with `GROUND_TRUTH.yaml` plus the `sdlc-pipeline` demo target; each output checked by a real run on 2026-12-14) |
| 1.4 | A raw loop with no framework: model call, tool call, tool result, repeat until done; 1–2 real tools; max steps | done | `examples/raw_loop/raw_loop.py` (2 tools: `list_endpoints`, `propose_name`; `--max-steps`; JSON-lines trace); `uv run python examples/raw_loop/raw_loop.py`; live run through Claude Code headless: `examples/raw_loop/traces/live-claude-code-haiku.jsonl` (6 steps, $0.020); tests: `make test M=W01` |
| 1.5 | Notes on what was tedious (state, retries, tool schemas, streaming) | done | [`docs/agent/RAW_LOOP.md`](agent/RAW_LOOP.md) |
| 1.6 | Shortlist of 3 frameworks against the problem's needs | done | [`docs/agent/FRAMEWORK.md`](agent/FRAMEWORK.md#shortlist) (LangGraph, Claude Agent SDK, plain Python or Temporal, against 8 needs) |
| 1.7 | Spike of the top 2 (at most 2 h each) | done | `examples/raw_loop/raw_loop.py` (plain Python) and `examples/raw_loop/spike_langgraph.py` (LangGraph); the parity test `test_W01_T02_spike_langgraph_matches_the_raw_loop` in `examples/raw_loop/tests/test_raw_loop.py` |
| 1.8 | The pick, with its trade-offs | done | [`docs/agent/FRAMEWORK.md`](agent/FRAMEWORK.md#decision); DECISIONS.md first table ("LangGraph for the scanner", 2026-12-05); W01-D1 in `docs/progress/W01.md` (folded into DECISIONS.md at merge) |
| 1.9 | How to run the agent and the evals | done | Agent: `uv run telltale scan fixtures/repos/custom_loop --dry-run` ([README: Example inputs](../README.md#example-inputs)) and `uv run telltale demo all --mode replay --headless` ([Quick start](../README.md#quick-start)). Evals: `uv run python evals/run.py --fast --gate`, `make evals` ([README: Evals](../README.md#evals)) |
| 1.10 | A step-by-step trace from every run | done | Every scan traces itself (`init_self_tracing` in `scanner/src/telltale_scanner/graph.py`): a span per LangGraph node plus a `chat <model>` span per LLM call with tokens, cost and latency. [README: Seeing a run's trace](../README.md#seeing-a-runs-trace) gives the commands and a real excerpt. Known gap: LLM spans are not nested under their node (handed to H03-T05) |
| 1.11 | An architecture sketch | done | The scanner loop: Mermaid diagram in [README: Why an agent](../README.md#why-an-agent). The product: [README: Architecture](../README.md#architecture), `docs/images/architecture.png` |
| 1.12 | Reflection: what the framework made easy and what it got in the way of | done | [`docs/agent/FRAMEWORK.md`](agent/FRAMEWORK.md#reflection-what-langgraph-made-easy-and-what-got-in-the-way) |

## Week 2: the harness (module H03)

| # | Item (criterion) | Status | Evidence |
|---|---|---|---|
| 2.1 | Failure analysis: run the agent over the golden set, tag each failure with a category, link the top categories to fixes with before/after (`w2-failure-analysis`) | done | [`docs/harness/FAILURE_ANALYSIS.md`](harness/FAILURE_ANALYSIS.md): a live golden run (25 golden repos + 4 demo targets), 11 categories (one per failure: `scanner/src/telltale_scanner/harness/failures.py`), fixes linked, before/after; re-run with `uv run python -m telltale_evals.h03_golden run --profile after` |
| 2.2 | Tool robustness: retries with backoff, jitter and a cap; schema-validated tool calls; tests for a killed tool, malformed data and an empty result (`w2-tool-robustness`) | done | Retries with exponential backoff, jitter and caps, only on retryable errors: `core/src/telltale_core/retry.py` (LLM adapter, decide client, downloads); validated LLM output with one repair retry and typed clean failures (`scanner/src/telltale_scanner/harness/errors.py`); tests for a killed tool, malformed data and an empty result in `scanner/tests/unit/harness/test_h03_t02_robustness.py` and `test_h03_t02_external.py` |
| 2.3 | Errors returned to the model in an actionable form | done | Validation errors go back to the model in the repair retry, and stops carry a `next_action` instead of a stack trace (`scanner/src/telltale_scanner/harness/errors.py`, H03-T02); week-1 raw loop returns `{"error","hint"}` (`examples/raw_loop/raw_loop.py`) |
| 2.4 | Context and state: truncation of old steps, what lives in the prompt vs what is fetched on demand, loop detection in the agent's own loop, state persistence (`w2-context-state`) | done | [`docs/harness/CONTEXT.md`](harness/CONTEXT.md): what is in the prompt vs fetched on demand, the state the scanner keeps per run and why that is its persistence; fix-loop history within a token budget (`scanner/src/telltale_scanner/harness/context.py`); a loop guard plus Telltale's own loop detector on its self-trace (`scanner/src/telltale_scanner/harness/guard.py`, `scanner/src/telltale_scanner/harness/selfwatch.py`) |
| 2.5 | Guardrails: per-run step and cost caps with a clean stop, confirmation before writes, an injection-through-tool-result test (`w2-guardrails`) | done | Per-run step and cost caps with a clean stop and partial report (`scanner/src/telltale_scanner/harness/guard.py`, `scanner/src/telltale_scanner/harness/costs.py`, config `harness.*` in `telltale.config.example.yaml`); a confirmation gate before the scanner writes a branch or commit (`scanner/src/telltale_scanner/harness/confirm.py`, `--yes`); the injection-through-tool-result test and guard (H03-T04; live case in `FAILURE_ANALYSIS.md`) |
| 2.6 | Observability and cost: average and p95 cost and latency per run, and where the cost goes (`w2-observability-cost`) | done | Average **$0.023** (p95 $0.086) and p95 **88 s** per run across the golden set, by node and by model: `EVALS.md` rows `harness.own_agent`, README "Harness"; per-step tokens, latency and cost are in the self-trace (README "Seeing a run's trace") |
| 2.7 | Golden cases grown from the failures found, with pass rate per failure category (`w2-golden-growth`) | done | Golden cases from the failures found (`fixtures/repos/extended/h03_binary_artifacts`, `fixtures/repos/extended/h03_inject_tool_comment`, plus offline fault cases); pass rate per category 3/10 → 8/10 (`FAILURE_ANALYSIS.md`); the agent golden set is 54 cases (week 3) |
| 2.8 | Harness docs: a diagram of the loop, tools, state and guards, plus dated decisions with their measured effect (`w2-harness-docs`) | done | README "Harness" section with a Mermaid diagram and [`docs/images/harness.png`](images/harness.png) (loop, tools, state, guards); dated decisions with measured effect in `DECISIONS.md` "H03 decisions" |

## Week 3: evals of the agent (module E01)

| # | Item | Status | Evidence |
|---|---|---|---|
| 3.1 | Eval design: the quality dimensions and why they matter to the user | done | [`docs/agent/EVAL_DESIGN.md`](agent/EVAL_DESIGN.md): 5 dimensions (discovery, naming quality, patch safety, coverage, efficiency) and why they matter to the user |
| 3.2 | Dataset: 50+ cases including edge and adversarial cases, with a dev / held-out split | done | 54 cases / 138 labelled endpoints, including 6 adversarial (planted injections, decoy calls) and edge cases (empty repo, monorepo, JS-only noise): `evals/data/agent/dataset.yaml`; dev 39 / held-out 15 by hash in `evals/data/agent/split.yaml` |
| 3.3 | Code-based graders | done | `evals/src/telltale_evals/agent/graders.py`: exact/fuzzy endpoint match, required fields, manifest schema, behaviour unchanged (AST) and tests re-run on the committed branch, coverage, efficiency |
| 3.4 | LLM-as-judge with a rubric, and its agreement with human labels | done (reference labels by Claude, not a human; human labels pending) | [`docs/agent/JUDGE_RUBRIC.md`](agent/JUDGE_RUBRIC.md) and `evals/src/telltale_evals/agent/judge.py`; agreement with Claude-made reference labels (the user chose not to hand-label): within ±1 on 100% for both scales, Spearman 0.87 / 0.76, in [`docs/agent/JUDGE_AGREEMENT.md`](agent/JUDGE_AGREEMENT.md); human agreement stays pending in `EVALS.md` |
| 3.5 | Trajectory checks (right tools, sensible order, no wasted steps) | done | `evals/src/telltale_evals/agent/trajectory.py`: right nodes and tools, sensible order, no repeated identical calls, no fix-loop step without progress, retries counted |
| 3.6 | Variance: repeated runs, mean and spread | done | 3 live runs of the dev set, mean ± sd per metric (`EVALS.md` "Agent evals", `evals/results/e01/`) |
| 3.7 | Baseline per dimension, with cost and latency | done | Baseline per dimension with cost ($0.020 per repo) and latency (11.9 s, p95 19.5 s): `EVALS.md` "Agent evals" |
| 3.8 | The evals catch a weakened agent | done | 3 of 3 weakened agents score lower (rules-only naming, call-site rules disabled, broken planner): `EVALS.md` "Weakened agents", with the threshold-change disclosure |
| 3.9 | Improve with evidence: 2 changes, before/after, no regressions | done | Two changes kept, one at a time with before/after and no regression: naming prompt v3 (specificity 4.20 → 4.36, cost $0.020 → $0.016) and discovery of helper-built tools (recall 0.929 → 0.960); one change rejected (×2.9 cost): `EVALS.md` "Improvements" |
| 3.10 | Held-out run once, honest report | done | Held-out run once (logged in `evals/results/heldout_log.jsonl`): recall 0.87, precision 1.00, safe commits 1.00; reported honestly in `EVALS.md` |
