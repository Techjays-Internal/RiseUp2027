# Rise Up 2027 — Write-up, Week 1

**Name:** Agnes · **Team:** tj-dev · **Track:** Engineering · **Week:** 1
**Topic / blip:** Agentic frameworks · project blip: Token-cost engineering / Model routing

## What I tried

An **LLM Spend Auditor agent**: an engineering lead asks "Where are we wasting money on LLM calls?"
and the agent investigates a month of LLM gateway logs (synthetic, ~6,700 calls across 5 features),
finds waste (overkill model, no prompt caching, retry storms), works out the dollar cost of each, and
suggests a fix. It can create fix tickets, but only after a human says yes.
I built it twice: first as a raw loop with no framework, then in PydanticAI after spiking it
against the OpenAI Agents SDK.

## What worked

- **The agent finds the injected waste with exact savings.** I checked this with 15 eval cases. The
  data generator injects known waste, so each case has an exact correct answer (an oracle), not an LLM judge.
  - Result: **15/15 pass**, precision 1.0, recall 1.0, 0 false alarms, all savings within ±10%.
  - Average run: 23.6 s, 3.7 model calls, ~21k tokens.
  - Includes a trap case: the most expensive feature is clean, and the agent correctly doesn't flag it.
- **Typed output through a limited gateway.** PydanticAI returned a validated `Report` even though
  subAPI can't combine tools with `response_format`.
- **Guardrail on the write action.** With "create tickets", the agent asks y/N per ticket and
  respects a "no".
- **Every run writes a step-by-step JSONL trace** with model calls, tool calls, tokens and latency.
- **Fresh-clone test passed.** In a clean folder: new venv, install, generate data, run the agent and evals.
- **`bootcamp-submit` evaluation: 96/100.** Points were lost on the golden set (needs failure-derived,
  harder cases), the trace (tool latency is `null`), the run instructions (one-line gateway check) and
  the problem statement (no ambiguous example). All four are in the Week 2 plan.
- **Honest caveat:** both frameworks scored 15/15, so this eval set is too easy to tell agents apart.
  Harder cases are planned for Weeks 2–3.

## What I'd reuse

- **Synthetic data with injected faults + oracle** (`data/generate.py`). This pattern works for any
  "find the problem in the logs" agent: you get exact, cheap evals without real customer data.
- **Deterministic maths tools** (`estimate_savings`). The model decides *what* to check, and code
  does the arithmetic, so the dollar figures are exact.
- **subAPI** for development without a paid key. One `.env` and any OpenAI-compatible framework works.
- **Eval runner with adapters** (`evals/run_evals.py`). It runs the same golden set against several
  agent versions, which made the framework comparison fair.

## What I'd warn others about

- **Windows Smart App Control blocks unsigned native code.** LangGraph's dependency `uuid_utils`
  (a DLL) and the `bootcamp-submit` Windows installer were both blocked. Check imports on day one.
  Don't turn it off: it can't be turned back on without resetting Windows. WSL works.
- **Parallel tool calls + `input()` = a dead run.** PydanticAI runs tool calls in threads, so three
  confirmation prompts read the terminal at once, and the run exited after the first answer. Evals
  didn't catch it because they stub out the human. Fix: a lock for now; deferred tool approval in Week 2.
- **subAPI limits:** it can't send `tools` and `response_format` together, it rejects
  `temperature`/`max_tokens` by default, and it adds ~4 s and ~790 tokens per call. Latency numbers
  reflect the dev gateway, not production.
- **OpenAI Agents SDK uploads traces to OpenAI by default.** Disable it (`set_tracing_disabled`)
  when you use another endpoint.
- **Don't name a module `trace.py`**: it shadows the Python standard library.

## Where is the documentation / Repo

Submitted with `bootcamp-submit` to `Techjays-Internal/RiseUp2027`, branch
`submissions/engineering/agnes-techjays/week-1`
(https://github.com/Techjays-Internal/RiseUp2027/tree/submissions/engineering/agnes-techjays/week-1). `README.md` covers the problem, architecture and how to run it;
`DECISIONS.md` has dated decisions, the framework comparison table and the Week 1 reflection.

## What I'll demo

Live in the terminal:

1. "Where are we wasting money?" → ranked findings, $33.13 of $114.75.
2. Trap question about the clean, most expensive feature → no false alarm.
3. "Create tickets" → y / n / y, and the agent respects the "no".
4. The trace file for one run.
5. Eval results and the framework decision.
