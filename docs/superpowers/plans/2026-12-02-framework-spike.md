# Week 1 Wednesday: framework spike plan

Goal (playbook): shortlist 3 frameworks, spike the top 2 for at most 2 hours each, record the choice and the reasons in DECISIONS.md. Thursday rebuilds the agent in the winner.

Prepared 2026-12-01 from current docs and PyPI, plus a one-tool smoke test of each candidate through SubAPI (`claude/sonnet`).

## Shortlist

| | OpenAI Agents SDK | LangGraph (+ langchain) | Google ADK (+ LiteLLM) | PydanticAI (reserve) |
|---|---|---|---|---|
| Version checked | openai-agents 0.26.1 | langgraph 1.2.24, langchain-openai 1.8.5 | google-adk 2.15.1, litellm 1.111.1 | pydantic-ai 2.77.0 |
| Smoke test via SubAPI | **Pass**, 5.8 s | **Pass**, 7.1 s | **Fail**: "Only text message content is supported" (LiteLLM sends content parts) | not run |
| Point at SubAPI | `OpenAIChatCompletionsModel` (Responses API is the default and SubAPI lacks it) | `ChatOpenAI(base_url=...)` | `LiteLlm("openai/claude/sonnet", api_base=...)` | `OpenAIChatModel` + `OpenAICompatibleProvider` |
| Per-run context to tools | `RunContextWrapper[T]`, `Runner.run(..., context=)` | `ToolRuntime[Ctx]`, `invoke(..., context=)` | session state only (DB conn via closure) | `RunContext[Deps]`, `deps=` |
| Approval (refund > $50) | `needs_approval=callable`, interruptions, `RunState` resume (JSON-serialisable) | `interrupt()` in tool or `HumanInTheLoopMiddleware`, needs checkpointer | `require_confirmation`, not with DB sessions | `ApprovalRequired`, deferred tools |
| Trace hooks for our JSONL | `RunHooks` (llm/tool start/end) | callbacks (`on_llm_end` usage, tool start/end) | plugins | `Hooks` capability |
| Week 2 persistence | `SQLiteSession` | checkpointers (SQLite/Postgres), strongest | session services | build our own |
| Step limit (default) | `max_turns` (10) | `recursion_limit` (10,007: set ~25) | `max_llm_calls` (500) | `request_limit` (50) |

**Spike: OpenAI Agents SDK and LangGraph.** ADK is out after the smoke test (one more translation layer on an emulated endpoint, and approvals don't work with database sessions). Mastra is TypeScript. PydanticAI is the fallback if one spike fails badly.

## Ground rules for both spikes

- Branch `feat/framework-spike`, code under `spikes/<framework>/` (throwaway, not wired into the CLI).
- Reuse, don't rewrite: the same store (`build_db`), policy and tool functions from `support_resolver/tools`. Wrap them; the framework must not move a safety rule into the prompt.
- Same two tickets for both: `refund-in-window` and `refund-over-limit` (approve and deny), plus `prompt-injection` if time allows.
- Timebox: 2 hours each. Stop at the box even if unfinished; what didn't work is a finding.
- Score each on the sheet below while working, not from memory afterwards.

## Spike 1: OpenAI Agents SDK (2 h)

1. (15 min) Install in the project, `set_tracing_disabled(True)` (or a custom processor) so nothing is sent to OpenAI. Confirm no outbound trace export errors.
2. (30 min) Wrap `get_order`, `check_refund_eligibility`, `issue_refund`, `send_reply` as `@function_tool`s taking `RunContextWrapper[ToolContext]`. Run `refund-in-window` end to end: outcome `refunded`, refund row in the DB.
3. (30 min) Approval: `needs_approval` callable on `issue_refund` that is true when the computed amount (prior + this refund) is over $50. Run `refund-over-limit`, catch the interruption, approve or reject through `RunState`, resume. Check the DB and reply in both cases. Note: our tool currently asks the approver itself; decide whether the framework's pause replaces that or wraps it.
4. (20 min) `RunHooks` writing our existing JSONL events (model call tokens and latency, tool args and results). Check usage is present on the Chat Completions path.
5. (15 min) Check what the request body contains (SubAPI `X-SubAPI-Ignored-Params` header or a logging client): any `parallel_tool_calls`, `tool_choice`, `strict` sent by default.
6. (10 min) Fill in the score sheet.

## Spike 2: LangGraph (2 h)

1. (15 min) Install; use `langchain.agents.create_agent` (the `langgraph.prebuilt.create_react_agent` import is deprecated). `recursion_limit` about 25.
2. (30 min) Wrap the same four tools with `@tool` and `ToolRuntime[ToolContext]` so the context parameter is hidden from the model. Run `refund-in-window` end to end.
3. (30 min) Approval: `interrupt()` inside `issue_refund` above $50 (or `HumanInTheLoopMiddleware`) with a SQLite checkpointer and `thread_id`; resume with `Command(resume=...)`. Run approve and deny.
4. (20 min) Callback handler writing our JSONL events; confirm `on_llm_end` carries token usage every call.
5. (15 min) Confirm it never routes to the Responses API (SubAPI would return 501) and what fields it sends.
6. (10 min) Fill in the score sheet.

## Score sheet (fill in during the spikes)

| Criterion | Weight | Agents SDK | LangGraph |
|---|---|---|---|
| Works through SubAPI without hacks | 3 | | |
| Our tools and per-run context plug in cleanly | 2 | | |
| Approval pause/resume fits the $50 rule | 3 | | |
| Our JSONL trace (tokens, latency, tool calls) via hooks | 2 | | |
| Week 2 fit: persisted state, sessions, FastAPI | 2 | | |
| Lines of glue code for the same behaviour | 1 | | |
| Debuggability when something goes wrong | 1 | | |
| Bootcamp/team familiarity (LangGraph is the suggested default) | 1 | | |

Record the winner, the scores, and what surprised you in DECISIONS.md, then book office hours.

## Known risks going in

- Neither framework's default request fields through SubAPI are documented; check the ignored-params header.
- SubAPI can return two tool calls in one response; both frameworks must handle it.
- Approval: today `issue_refund` asks the approver synchronously. A framework pause is closer to Week 2's FastAPI design (pending, then a separate decision). Prefer the pause if it is clean.
