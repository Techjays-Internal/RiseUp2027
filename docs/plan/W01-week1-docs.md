# W01 — Week-1 playbook docs and RiseUp evidence map

- **Purpose:** Close the week-1 playbook gaps and make every playbook item easy to find for the grader.
- **Depends on:** M15 (merged). Runs in parallel with H03 and E01. W01 owns `README.md` sections "Who it's for", "Why an agent", "Example inputs", "Framework choice", "Seeing a run's trace" and "RiseUp evidence map"; `docs/RISEUP.md`; `docs/agent/`; `examples/raw_loop/`.
- **Design refs:** RiseUp 2027 Engineering 3-Week Playbook (user, 2026-12-14); DECISIONS.md "RiseUp playbook alignment".

## Tasks

### - [x] W01-T01 — Problem framing
**Subtasks**
- [x] README: who the user is (the platform/security engineer running AI agents, and the agent developer), the task, what "done" looks like (measurable)
- [x] README: one paragraph on **why Telltale's own agent (the scanner) needs an agent and not a single LLM call** (multi-step: discover → name → plan → patch → verify with tool feedback and a fix loop)
- [x] README or `docs/agent/EXAMPLES.md`: **5 example inputs** (repos or requests) with the expected behaviour for each, linked to golden cases

**Test cases**
- [x] W01-T01-G1 `scripts/readme_check.sh --static` passes; every link resolves

### - [x] W01-T02 — Raw loop and framework choice
**Subtasks**
- [x] `examples/raw_loop/`: a small hand-written agent loop (no framework, about 150 lines). The model call (Claude Code headless via `telltale_core.llm`, D-07) chooses a tool, the tool runs, the result goes back, and it repeats until done. It has 1–2 real tools from the scanner's naming task (list endpoints in a file; propose a name), a **max-steps limit**, and its own trace. Runnable offline with a scripted model (`--model scripted`) and live with Claude Code
- [x] `docs/agent/RAW_LOOP.md`: what was tedious to hand-roll (state, retries, tool schemas, streaming, tracing), measured where possible
- [x] DECISIONS-ready text (in the progress file): framework shortlist of 3 (LangGraph, Claude Agent SDK, plain Python/Temporal) against the scanner's needs; the 2 spikes (time-boxed: the raw loop plus a LangGraph equivalent of one node); the decision; and a **reflection** on what LangGraph made easy and what got in the way

**Test cases**
- [x] W01-T02-G1 The raw loop runs offline with the scripted model and stops at max-steps on a looping script
- [x] W01-T02-B1 A tool error is returned to the model as an actionable message, not a stack trace

### - [x] W01-T03 — Trace visibility and the evidence map
**Subtasks**
- [x] README "Seeing a run's trace": how to view the step-by-step trace of a scanner run (model calls, tool calls, results, tokens, latency) from Telltale's self-tracing, with a real example excerpt
- [x] `docs/RISEUP.md`: every playbook item (project expectations, weeks 1–3) → evidence (file path or command) or "not applicable: reason", with the status. Linked from the README contents. Weeks 2–3 rows point at H03/E01 outputs (filled in as they land)

**Test cases**
- [x] W01-T03-G1 Every row in `docs/RISEUP.md` has evidence or an N/A reason; the link check passes

## Acceptance
- [x] Every week-1 playbook item is evidenced or marked N/A with a reason
