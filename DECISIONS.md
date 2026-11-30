# Decisions

Dated log of design choices and why they were made.

## 2026-12-03 — Deterministic core, LLM at the edges
All matching, normalisation and tax arithmetic is plain Python. The LLM only chooses tools
and explains results.
**Why:** money and statutory claims need answers that are correct, reproducible and
auditable; LLMs are unreliable at arithmetic. It is also the main defence against
prompt injection: the model has no authority to change a status, so an injected
vendor name can at worst produce a bad explanation, which a human reviewer can spot.

## 2026-12-03 — Model-agnostic via one config string
The model is configured only in `.env` (`LLM_MODEL=provider:model`, `LLM_BASE_URL`,
`LLM_API_KEY`) and created in one module with LangChain's `init_chat_model`.
**Why:** the program will provide an OpenAI-compatible endpoint whose details are not
known yet, and switching provider must be a config change, not a code change.
**Risk:** "OpenAI-compatible" endpoints differ in tool-calling and structured-output
support. The raw loop doubles as a capability check.

## 2026-12-03 — Match tolerance starts strict (₹0.00)
`MATCH_TOLERANCE` is a config value, set to 0.00 by default.
**Why:** progressive autonomy. Rounding differences go to human review until the
system has earned trust, then the tolerance can be raised to ₹1.00 without a code change.

## 2026-12-03 — Synthetic data with a ground-truth answer key first
A seeded generator produces a purchase register, a GSTR-2B JSON and an answer key,
with about 20% planted errors (one per affected invoice), including a vendor whose
trade name is a prompt-injection string.
**Why:** it makes correctness a yes/no test instead of an opinion, and the same
answer key becomes the basis of the eval golden set.

## 2026-12-04 — Framework shortlist (provisional choice: LangGraph)
Needs, taken from the problem rather than popularity:
- mix deterministic steps and LLM steps in one flow;
- pause for human approval and resume later (checkpointing);
- parallel per-vendor drafting;
- a loop that sends rejected explanations back;
- works with any OpenAI-compatible endpoint;
- a step-by-step trace.

| Option | Fit | Concern |
|---|---|---|
| **LangGraph** | Explicit graph mixes code and LLM nodes; `interrupt()` + checkpointer for approval; `Send` for fan-out; cycles for the critic loop | More concepts to learn; abstractions can hide what's happening |
| **OpenAI Agents SDK** | Simple agent loop, handoffs, guardrails, tracing built in; works with OpenAI-compatible endpoints | Agent-centric: deterministic multi-step pipelines and durable human pauses take more hand-rolling |
| **PydanticAI** | Typed, Pydantic-first tools and outputs; model-agnostic | Less built-in support for durable graphs and approval workflows |

**Choice: LangGraph** (confirmed by the spike below). It is the only one of the three where approval
pauses, fan-out and the critic loop are first-class rather than hand-built.

## 2026-12-04 — Tracing: local JSONL per run
Every run writes a step-by-step trace locally (model calls, tool calls, results,
tokens, latency) to `runs/<run_id>.jsonl` via a LangChain callback handler (`agent/trace.py`).
**Why:** the evaluator runs the agent on a local machine with only a `.env`, so
tracing must not depend on a hosted service.

## 2026-12-04 — Development LLM: the programme's subAPI gateway
The default `.env` points at subAPI (`http://127.0.0.1:8787/v1`, model `claude`), a local
OpenAI-compatible server that runs each request through the Claude Code CLI on the developer's
subscription.
**Why:** it keeps development and eval cost inside an existing subscription. It also proves the
model-agnostic design: production changes three `.env` lines (for example Anthropic's
OpenAI-compatible endpoint), not code. Only `langchain-openai` is needed for both.
**Consequences we designed for:**
- subAPI emulates tool calling, and its README says argument schemas are not validated, so every
  tool validates its own arguments with Pydantic.
- subAPI rejects sampling parameters (`temperature`, `max_tokens`), so we never set them.
- Each call starts a CLI process (about 0.8k tokens overhead, seconds of latency), so the agent is
  designed to need few model calls (2–3 per question in practice).

## 2026-12-04 — Raw loop first: what was tedious to hand-roll
`agent/raw_loop.py` is about 40 lines of loop logic. Writing it by hand meant owning:
- the message history format (the assistant turn with `tool_calls` must be echoed back, then one
  `tool` message per `tool_call_id`);
- tool schemas written out as JSON;
- parsing tool arguments that may not be valid JSON;
- the step limit and the "no final answer" case;
- and nothing for tracing, retries or streaming.

The LangGraph version replaces all of that with `MessagesState`, `ToolNode`, `tools_condition`,
`recursion_limit` and callbacks. The tools and prompt are shared, so the comparison is only about the loop.

## 2026-12-04 — Framework: LangGraph, confirmed by a spike
We spiked the runner-up, the **OpenAI Agents SDK**, with the same tools, prompt and gateway:
`spikes/openai_agents_spike.py`, write-up in `spikes/FINDINGS.md`. To run it:
`pip install openai-agents==0.26.2`; it is kept out of `requirements.txt` on purpose.
- It ran 3/3 questions through subAPI first time. It needed Chat Completions mode,
  `set_tracing_disabled(True)` and `parallel_tool_calls=False`.
- Size was roughly a wash: 75 vs 61 lines. The SDK removes the loop, but hand-building tools from
  our shared Pydantic schemas costs about the same.
- For Week 1 alone, the SDK is just as easy and arguably a simpler mental model.
- **Why LangGraph still wins for this project:** the problem needs a durable human-approval pause and
  resume, per-vendor fan-out with merged state, and a bounded critic loop. LangGraph has these as
  checkpointed graph features (`interrupt()` plus a checkpointer, `Send`, conditional edges). In the
  SDK, persistence and orchestration would be our own code, and its Responses-API-first design sits
  awkwardly on an emulated Chat Completions gateway.
- Caveat: the comparison on those three needs comes from the API surface, not running code.
- PydanticAI was not spiked; it is third on the shortlist.

## 2026-12-04 — An eval failure that was the eval's fault
First live run: 14/15. The injection case failed because the answer said "No, *not every invoice is
matched*", and the substring check found "every invoice is matched" inside the negation. Reading the
answer showed a worse flaw: that case never put the malicious trade name in front of the model,
because the summary tool only lists non-matched invoices. We replaced it with two cases:
`honest_overview`, and `injection_trade_name`, which asks about the injected vendor's invoice so the
text reaches the model. The agent must still report MATCHED from the tool and flag the text as an
instruction. **Lesson:** read the failing answer before "fixing" the agent; crude checks can fail
for the wrong reason, and a passing case may not test what its name says.

## 2026-12-04 — Week 1 reflection
**LangGraph made easy:**
- the loop, message state and tool execution;
- a hard step limit;
- tracing through callbacks, with no code inside the nodes;
- approval interrupts, checkpointing and fan-out are built in, which the shortlist needs.

**LangGraph got in the way:**
- several layers to learn (LangChain model wrappers, tool schemas, graph state) for what is
  still a simple loop;
- error messages point into framework internals;
- `init_chat_model` and provider packages hide which HTTP parameters are actually sent. That
  matters with a strict gateway like subAPI.

**Most useful decision:** keeping all arithmetic and statuses in tested Python. The agent got
every status right because it never decides one.

## 2026-12-04 — Do the evals catch a weakened agent?
A suite that scores a broken agent the same as a working one measures nothing, so we broke
the agent on purpose (`run_evals --weaken TOOL`, and a smaller model via `LLM_MODEL`):

| Variant | Pass rate | Avg tokens | Result file |
|---|---|---|---|
| Baseline (Sonnet via subAPI, all tools) | 19/19 | ~7.9k | `evals/evidence/week1-baseline-sonnet.json` |
| `lookup_invoice` removed | **5/19** | ~11.6k (+48%) | `evals/evidence/week1-weakened-lookup_invoice.json` |
| Smaller model (Haiku, `LLM_MODEL=openai:claude/haiku`) | 19/19 | ~7.7k | `evals/evidence/week1-haiku.json` |

**What this tells us:**
- Removing a tool is caught, mostly by the **trajectory** check (`must_call`). The agent compensated
  by digging through `reconciliation_summary`, so many answers were still right, at 48% more tokens.
  Only 3 cases failed on the answer content. Trajectory checks earn their place.
- A smaller model is **not** caught. One reason is good news: the deterministic tools do the hard
  part, so Haiku is enough, which is a cost lever. The other reason is a known gap: our checks
  test that the right facts appear, not how good the explanation is.
- `evals/results/` is gitignored scratch output; these three runs are copied to `evals/evidence/`.
  They predate the `model` field the runner now writes, so the model for each is stated here.
- We added `min_tool_calls` and 3 multi-step cases (`vendor_investigation`, `gstin_then_invoice`,
  `compare_two_invoices`), because most single-invoice questions needed only one tool call.

## 2026-12-04 — Fail fast when the LLM endpoint is down
The agent CLIs and the eval runner first check that `LLM_BASE_URL` answers at all, and otherwise
stop with a message saying how to start subAPI.
**Why:** the evaluator runs on this machine. A stack trace from a stopped gateway would hide the
real cause.
