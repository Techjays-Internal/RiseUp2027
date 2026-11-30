# Decisions

Newest last. Each entry: what we chose, what else we considered, why.

## 2026-12-01: Problem: AP invoice approval

Chose an accounts-payable agent that decides APPROVE / HOLD / REJECT for vendor invoices.
Considered plain document extraction (rejected: one LLM call does it, no agent needed),
meeting-notes-to-actions (hard to label objectively), PR review (hard to score).
Why: the agent has to choose lookups based on what's on the page; it has a write action to
guard in week 2 (posting to the ledger); prompt injection through the invoice text is a
realistic attack; and the outcome is objectively checkable.

## 2026-12-01: Synthetic data with oracle labels

All vendors, POs, receipts and invoices are generated from a fixed seed (`datagen.py`).
No customer data (program rule). Each case's expected answer comes from `oracle()`, a direct
implementation of the policy over the ground-truth data, and the generator fails if it
disagrees with the scenario's intended label. So labels don't depend on the agent, and the
set can grow to 50+ cases for week 3 without hand-labelling.
Trade-off: generated invoices are cleaner than real ones. Two layouts with different labels
and column orders for now; scanned/noisy variants later.

## 2026-12-01: Model access through an OpenAI-compatible endpoint

The agent only talks to `/v1/chat/completions` with tools; base URL, key and model come from
`.env`. Dev runs on SubAPI (Claude via subscription, no paid key); Ollama with an open model
(`qwen3:4b`, sized for an 8 GB machine) is the swap target. This keeps the week 3 model-swap
test a config change.
SubAPI constraints we design around: tool calling is emulated and arguments aren't validated
(so `tools.py` checks them), no image input (so the invoice is read as text by a tool, and
the model never needs vision), `tools` can't be combined with `response_format`, and
sampling params like `temperature` aren't honoured.

## 2026-12-01: Final answer via a `submit_decision` tool

The run ends when the model calls `submit_decision`, not when it writes prose. The harness
validates the call (known decision, known codes, APPROVE has no codes, REJECT has a reject
code) and sends errors back for a retry. Considered a JSON reply parsed from text: less
reliable, and structured output can't be combined with tools on SubAPI. A terminal tool also
makes the trajectory easy to check later.

## 2026-12-01: Tools: four lookups, coarse-grained

`read_invoice`, `lookup_vendor` (also returns the vendor's open POs), `get_purchase_order`
(lines with received quantity merged in), `check_duplicate_invoice`. Each model call through
SubAPI costs a few seconds and ~2k prompt tokens, so fewer, richer tools mean fewer steps.
Arithmetic is left to the model for now; it's a likely failure point to measure before
adding a calculator tool.
The playbook suggests 1–2 tools for the raw loop; we used all four because the policy can't
be decided without them, and they're shared unchanged by the framework version.

## 2026-12-01: Raw loop first (no framework)

`raw_loop.py`: model call → run requested tools → append results → repeat, until a valid
`submit_decision` or `AGENT_MAX_STEPS` (default 12) model calls. If the model answers in
prose, it gets one nudge per turn to call `submit_decision`.

What was tedious to hand-roll:
- Message bookkeeping: echoing the assistant's `tool_calls` back exactly and pairing each
  result with its `tool_call_id`.
- Argument parsing and validation for every tool, because the endpoint doesn't enforce schemas.
- Deciding what ends a run (prose answer, invalid decision, step limit) and keeping that
  logic out of the tools.
- Trace plumbing: timing and token counts around every call.
- Not yet done and clearly next: retries/backoff on transient errors, streaming, state across
  runs, context trimming for long runs.

### First runs (raw loop, Claude Sonnet via SubAPI, 2026-12-01)

The five README examples (case-001..005) all returned the expected decision and codes.
4–5 model calls per invoice, 20–42 s wall time, ~20–35k prompt tokens per run. The agent
followed the policy order unprompted (vendor → duplicate → PO) and stopped early on
REJECT cases. On the unknown vendor it fell back from tax ID to name before rejecting.
Observed: SubAPI's reported `prompt_tokens` is not monotonic across steps of one run (9k then
5k while the conversation grows), probably cache accounting in the CLI. Token totals in
traces are "as reported" until this is understood (week 2).

### Model swap, first check (2026-12-01)

- `claude/haiku` via SubAPI: case-003 correct (HOLD, PRICE_MISMATCH), 5 model calls, 30 s.
  Config-only swap works.
- Local `qwen3:4b` via Ollama on the dev machine (M1, 8 GB): first model call did not
  return within 420 s. Ollama's GPU discovery timed out under memory pressure and it fell
  back to CPU; its default 4k context is also smaller than our ~9k-token runs. Not a usable
  swap target on this machine as-is. Options for week 3: restart Ollama with free memory
  (Metal) and a smaller model + larger `num_ctx`, or an OpenAI-compatible endpoint serving an
  open model elsewhere. Sonnet ↔ Haiku is the swap test we can run today.

## 2026-12-01: Python 3.12 via uv

System Python is 3.15; some dependencies don't ship wheels for it yet. Pinned 3.12 in
`.python-version`.

## 2026-12-01: Framework spikes: LangGraph vs PydanticAI (choice pending office hours)

**Shortlist** against this problem's needs (OpenAI-compatible Chat Completions with emulated
tools on SubAPI; final answer as a tool; week 2 needs confirm-before-write, step/cost caps,
state persistence; our own trace):

| | LangGraph 1.2 | PydanticAI 2.77 | OpenAI Agents SDK 0.26 |
|---|---|---|---|
| Chat Completions endpoint | `ChatOpenAI(use_responses_api=False)` | `OpenAIChatModel` | secondary to Responses API (SubAPI has no `/v1/responses`) |
| Final answer as tool | our own node | `ToolOutput` with Pydantic validation | built in |
| Confirm before write | interrupts | approval-required tools | human-in-the-loop |
| Caps | our own edges | `UsageLimits` (requests, tokens, cost) | max turns |
| Persistence | checkpointers | message history | sessions |
| Tracing | ours, in nodes | needed a `WrapperModel` for per-call latency | exports to OpenAI by default |

Dropped the Agents SDK: built around an API SubAPI doesn't serve, and default trace export to
an external service is a poor fit for a "no data leaves" rule. Spiked the other two.

**Spikes** (`src/invoice_agent/engines/`): both reuse `tools.py`, the system prompt and the
trace format unchanged. ~105 code lines each vs 67 for the raw loop; most of the extra is
keeping our trace. Parallel tool calls allowed in all three engines (same settings).

Results, Claude Sonnet via SubAPI, all 15 cases, one run each:

| Engine | Pass | Avg model calls | Avg prompt tokens | Avg wall |
|---|---|---|---|---|
| raw loop | 15/15 | 3.93 | 23.2k | 19.6 s |
| PydanticAI | 14/15 | 3.93 | 23.4k | 21.2 s |
| LangGraph | 15/15 | 3.93 | 22.1k | 18.0 s |

One run each, so the differences are noise. The single failure (PydanticAI, case-014
`math_error`) was the model stating 10,300 + 515 = 10,825 and approving: model arithmetic, not
the framework. Week 2 fix: give arithmetic to a tool.

**Observations**
- LangGraph: control flow is explicit, so the week 2 harness drawing *is* the graph; interrupts
  and checkpointers cover confirm-before-post and persistence. Costs: 44 transitive packages,
  and we still write the loop logic as nodes.
- PydanticAI: less code for week 2 (output validation retries, usage/cost limits, approval
  tools built in), 26 packages. Costs: the loop is hidden (latency needed a model wrapper),
  tool errors vs retries have their own semantics, and it prints a banner for a hosted tracing
  service until disabled.
- Neither needed workarounds for SubAPI beyond `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`.

**Leaning: LangGraph.** Week 2 is about owning the runtime around the model; an explicit graph
keeps every guard visible and testable, and it's the framework enterprise clients most often
already use. To confirm at office hours before the Thursday rebuild.

## 2026-12-01: LangGraph chosen

Going with LangGraph (see the spike entry above for the comparison). It is now the default
engine and a main dependency. The PydanticAI spike code is removed from the tree; it is in
git history (commit "Framework spikes ...") if we need to compare again. The raw loop stays as
a baseline engine (`--engine raw`), useful for checking what the framework adds.


## 2026-12-01: Three tools (duplicate check folded into vendor lookup)

The playbook asks for 2 to 3 tools in the framework version; we had four lookups. Folded
`check_duplicate_invoice` into `lookup_vendor`: passing the invoice number returns
`duplicate_invoices` for that vendor. The duplicate check always follows the vendor lookup
and needs its result, so it never needed to be a separate step.

Tools now: `read_invoice`, `lookup_vendor` (status, open POs, duplicates), `get_purchase_order`,
plus the terminal `submit_decision`.

All 15 cases, LangGraph, Claude Sonnet via SubAPI, one run:

| Tools | Pass | Avg model calls | Avg prompt tokens | Avg wall |
|---|---|---|---|---|
| 4 lookups | 15/15 | 3.93 | 22.1k | 18.0 s |
| 3 lookups | 15/15 | 3.13 | 18.4k | 14.0 s |

`case-014` (math error) passed this time but failed in 2 of the 3 runs before it: the model
sometimes accepts a wrong total. Still the top failure to fix.

## 2026-12-01: Arithmetic checked in code, not by the model

Worst failure from our own eval runs: `case-014` (total 10.00 too high) was approved in 2 of
5 runs; the model stated the wrong total "adds up".
Fix, in the harness rather than a fourth tool (keeps the playbook's 2 to 3 tools):
`submit_decision` now carries every line, the subtotal, tax and total as printed (placed
before the decision in the schema, so the model writes the figures down first). Before
accepting a decision the harness:
1. checks each reported figure appears in the invoice text (catches misread or invented
   numbers),
2. recomputes line amounts, subtotal and total in code,
3. sends the decision back if the arithmetic is wrong and MATH_ERROR is missing, or
   MATH_ERROR is claimed on correct figures. REJECT skips step 2 (policy stops earlier).
Considered a calculator tool: one more tool and one more model call per invoice, and the
model still has to remember to use it.

Results, LangGraph, Claude Sonnet via SubAPI, all 15 cases, **3 runs**:

| | Pass | Avg model calls | Avg prompt tokens | Avg wall |
|---|---|---|---|---|
| Before (1 run) | 15/15, but case-014 flaky | 3.13 | 18.4k | 14.0 s |
| Run 1 | 15/15 | 3.20 | 19.4k | 15.3 s |
| Run 2 | 15/15 | 3.20 | 19.6k | 15.7 s |
| Run 3 | 15/15 | 3.20 | 19.9k | 15.3 s |

The guard fired once in 45 runs: case-014, where the agent first tried to approve and was
sent back with "subtotal + tax = 10,815.00, but the total says 10,825.00". It then held the
invoice with MATH_ERROR. In the other two case-014 runs the agent caught the error itself.
No false bounces on the other 42 runs.

## 2026-12-01: Local model, second check

Re-tried Ollama with free memory: it found the M1 GPU (Metal, 5.3 GB) this time. With a 16k
context, `qwen3:4b` through the LangGraph engine got case-003 right (HOLD, PRICE_MISMATCH) in
the same 5 steps, but took ~400 s per invoice: Qwen3 "thinks" for 550 to 1,450 tokens at
every step. Sending `reasoning_effort: "none"` through Ollama's OpenAI-compatible API does not
turn thinking off (the reasoning moved into the answer and took twice as long).
Not needed for week 1. For the week 3 swap / weakened-agent test, next to try: a
non-thinking Qwen3 instruct variant, or an open-model endpoint off this 8 GB machine.

## 2026-12-04: Answers from the track leads

- **Scope:** fine as it is, no change.
- **Model swap (week 3):** swapping models through SubAPI is enough. The week 3 swap test will be
  Claude Sonnet ↔ Claude Haiku by config; no open-model endpoint needed.
- **Repo:** the bootcamp repo is private, so nothing in this project needs to change for a public
  release.

## 2026-12-04: Week 1 reflection — what LangGraph made easy, and what got in the way

**Made easy**
- Control flow as data. The run is three nodes (`model`, `tools`, `nudge`) and two conditional
  edges (`engines/langgraph_agent.py`, lines 97–103). Adding the "answered in prose → nudge" path
  and the stop conditions was one function each, and the shape of the run is readable in one place.
  In the raw loop the same logic was spread through a `for` loop body.
- Reuse. `tools.py` (functions, schemas, argument checks, the decision and arithmetic checks) and
  the trace format moved over unchanged; the framework only owns orchestration. That made the
  three-engine comparison cheap and keeps the harness logic framework-free.
- Room for week 2. Interrupts (confirm before posting to the ledger) and checkpointers (saved
  state) exist as built-ins, so the planned guards slot in as nodes rather than rewrites.

**Got in the way**
- The LangChain message layer. `AIMessage.tool_calls` arrives with arguments already parsed into
  dicts, and unparseable ones land in a separate `invalid_tool_calls` list. Our validator works on
  the raw JSON the model sent, so the tools node re-serialises arguments (`json.dumps(c["args"])`)
  and handles invalid calls on their own path. Two representations of one tool call.
- Defaults that guess. `ChatOpenAI` had to be pinned to Chat Completions
  (`use_responses_api=False`); SubAPI doesn't serve the Responses API.
- Step limits in the wrong unit. `recursion_limit` counts graph steps, not model calls, so the
  real limit (`AGENT_MAX_STEPS` model calls) lives in our own edges and `recursion_limit` is only
  a backstop (`max_steps * 3 + 5`).
- Weight. 44 packages pulled in for what is, today, a three-node loop. Worth it only because of
  the week 2 features above.
- Tracing. We kept our own per-step trace rather than the framework's hosted tracing, so timing
  and token counts are wrapped around each node by hand (`usage_metadata` for tokens).

**Week 1 status:** working end to end on LangGraph with 3 tools, 15 labelled cases, a pass/fail
runner and a trace for every run. Worst failure found (model arithmetic) moved into code and
verified over 3 full runs.

## 2026-12-04: Fresh-copy check

Copied exactly the files a submission takes (tracked plus untracked, nothing in `.gitignore`;
48 files, no `.env`, no `.venv`) into an empty folder and followed this README from the top:
`uv sync`, `cp .env.example .env`, `invoice-agent run data/invoices/case-003.pdf` (HOLD, as
expected), `invoice-agent eval --cases 2,14` (2/2). Works with SubAPI running.
Found one gap: `invoice-agent generate` rebuilt identical data and labels, but the PDFs differed
byte for byte because each carried its build time. The generator now stamps a fixed creation
date, so a rebuild is byte-identical; the invoices’ text is unchanged.

## 2026-12-04: Offline tests and a setup check

The only proof the agent worked was the eval, which needs a live model and takes minutes.
Added 20 pytest tests that run in under a second with no model or network: labels rebuilt from
the seed must match the committed cases; tools against the synthetic AP database; every harness
check on `submit_decision`; and the agent loop in both engines driven by a scripted fake model
(happy path, wrong arithmetic sent back then fixed, step limit). The real tools, checks and trace
run underneath the fake model, so the tests cover everything except the model itself.
Added `invoice-agent check [--live]`: settings, data, endpoint reachability and an optional
one-call model test, each with the fix when it fails. Most likely failure when someone else runs
this is SubAPI not running; it now says so instead of a connection error mid-run.
Scaling notes went into the README ("Taking it beyond the bootcamp") rather than code: what is
already built for it and what is not. Building queues or persistence now would be week 2 work
done early, without the evals to show it helps.
