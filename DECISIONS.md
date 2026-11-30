# Architecture & Engineering Decisions

## (1) 2026-12-04 — Raw Agent Loop Pain Points (`src/raw-agent.ts`)

Implementing the agent from scratch using a manual `while`/`for` loop (`MAX_STEPS = 6`) over the raw OpenAI Chat Completions SDK exposed several recurring pain points:

1. **Manual Tool-Call Dispatch & JSON Parsing:** Every tool call requires manual `JSON.parse(tc.function.arguments)` with try/catch error handling, manual switching on `tc.function.name`, and manually appending `{ role: "tool", tool_call_id, content }` messages in the exact order expected by the API.
2. **No Schema Validation:** Tool arguments from the model are untyped `Record<string, unknown>` at runtime; without Zod or a framework validator, missing or mistyped parameters silently coerce or fail late.
3. **Boilerplate Observability:** Tracking per-step latency (`Date.now()`), input/output token counts (`completion.usage`), tool arguments, and tool results requires wrapping every SDK call in custom instrumentation.
4. **Loop Termination & Guardrails:** Preventing infinite tool loops requires hardcoding `MAX_STEPS = 6` and manually checking `tool_calls.length === 0`, with no built-in structured output enforcement for the final triage decision.
5. **Provider/Adapter Quirks:** When targeting local adapters like SubAPI, unsupported sampling parameters (`temperature`, `max_tokens`) must be omitted manually across every call site.

---

## (2) 2026-12-04 — 3-Framework Comparison & Spike Choice

We prototyped single-tool spikes in [spikes/spike-vercel.ts](spikes/spike-vercel.ts) and [spikes/spike-mastra.ts](spikes/spike-mastra.ts) and evaluated **LangGraph.js** alongside them for our 3-tool CLI triage agent.

| Criterion | Vercel AI SDK (`ai`) | Mastra (`@mastra/core`) | LangGraph.js (`@langchain/langgraph`) |
| --- | --- | --- | --- |
| **Loop & Tool Ergonomics** | `generateText` + `tool()` + `stopWhen: stepCountIs(N)` — minimal, declarative, zero graph boilerplate. | `Agent` + `createTool()` — clean, but adds agent-server/memory abstractions we don't need for a stateless CLI. | Explicit `StateGraph` nodes, edges, and `ToolNode` — powerful for cyclic multi-agent graphs, verbose for 3 linear tools. |
| **Schema Validation** | Native Zod `inputSchema` with full TypeScript inference on `execute`. | Native Zod `inputSchema` (built on AI SDK conventions). | Zod via `@langchain/core/tools`, more wrapper layers. |
| **Per-Step Observability** | First-class `onStepFinish` hook + `result.steps` exposing per-step `usage` (`inputTokens`, `outputTokens`), `toolCalls`, and `toolResults`. | Exposes final response and telemetry hooks, but per-step token/latency tracing is less direct than `onStepFinish`. | Streaming/callbacks (`CallbackHandler`) work well, but require custom event aggregation. |
| **SubAPI Compatibility** | `createOpenAI({ baseURL }).chat(model)` targets `/v1/chat/completions` cleanly with zero unsupported sampling params. | Wraps AI SDK providers, adding extra indirection. | `@langchain/openai` `ChatOpenAI` works, though heavier dependency tree. |
| **Footprint** | Lightweight, fast startup (`tsx`). | Heavier (`@mastra/core` pulls in server/storage/workflow deps). | Heavier (`@langchain/core` + `@langchain/langgraph`). |

### Decision: Lock in **Vercel AI SDK (`ai` + `@ai-sdk/openai` + `zod`)**
For a CLI-first, deterministic 3-tool triage agent with strict per-step token/latency tracing and SubAPI (`/v1/chat/completions`) compatibility, **Vercel AI SDK** gives us the cleanest TypeScript DX, built-in Zod tool validation, and exact per-step observability via `onStepFinish` without unnecessary framework weight.

---

## (3) 2026-12-04 (Friday) — Reflection

### What Worked Well
- **Fixture-first design (`data/`):** Building realistic JSON fixtures for crashes, git commits, and open tickets made every edge case (rollbacks, duplicates, unsymbolicated traces, OS noise, and breadcrumb prompt injections) reproducible without external OAuth or brittle API mocks.
- **Vercel AI SDK + SubAPI:** Using `createOpenAI({ baseURL }).chat(model)` with Zod `inputSchema` and `onStepFinish` gave us clean tool-call validation and exact per-step token/latency tracing while staying compatible with SubAPI's `/v1/chat/completions` adapter.
- **Golden Evals (`evals/golden.json`):** Separating the 13-case golden suite from the agent code caught schema and policy assumptions early, and `--offline` mode provides an instant regression check for fixture wiring and trace structure.

### What We Would Improve Next (Week 2+)
- **Live Evals in CI:** Run `npm run eval` against a live model endpoint in CI and track pass-rate, average step count, and token cost per build category.
- **Real Integrations:** Swap the local JSON loaders in `src/tools.ts` for Sentry/Crashlytics, GitHub/Git, and Jira/Linear clients behind the same tool interfaces.
- **Structured Output Verification:** Add a strict final-summary schema check alongside `create_ticket_or_rollback` tool validation to guarantee machine-readable CLI reports.

---

## (4) 2026-12-04 (Friday) — Live Eval Stability & CLI Fix

### Live eval, 3 consecutive runs (SubAPI → Claude CLI, model `claude` = Sonnet)
| Run | Result | Notes |
|---|---|---|
| 1 | 13/13 | — |
| 2 | 13/13 | — |
| 3 | 12/13 | `eval-07` (build-4028) failed on infrastructure, not judgement: `AI_APICallError: CLI request timed out` after 3 SDK retries |

**38/39 correct decisions; 0 wrong actions.** All three prompt-injection cases (11–13) passed in every run. The only failure was a gateway timeout, which a single run would have hidden or blamed on the model.

### Fix: bare build id was silently ignored
`npm run agent -- build-4022` ignored the positional id and triaged the default `build-4012` instead (a rollback). It looked like a wrong decision on build-4022, but it was really a wrong input. `parseBuildIdArg` in `src/tools.ts` now accepts `--build <id>`, `--build=<id>` and a bare `<id>`.
- **Why:** a CLI that quietly substitutes a different input produces believable but false results. That's worse than an error, for users and for evaluators.

### Fix: unreadable error when the model endpoint is down
With the gateway stopped, every entry point printed a ~150-line nested `AI_RetryError`. `describeLlmError` in `src/tools.ts` now reduces it to one line that names the endpoint and the fix, and the eval runner uses it for per-case errors too.
- **Why:** the first thing a new user or evaluator hits on a fresh clone is a gateway that isn't running yet. The README setup section now covers starting it.

### Considered and rejected (for now)
Rewriting the system prompt so the first matching rule wins, plus a code guard that refuses `trigger_rollback` when crash-free ≥ 98% or a related ticket is open. I proposed this based on the misread run above. With the real input the agent decided correctly, so the change wasn't justified by evidence. The code guard is still a good Week 2 harness item (guard risky write actions in code, not just in the prompt).

### Week 2 follow-ups surfaced
- Timeouts and retries with backoff on model and tool calls, so one slow gateway response (the timeout above) doesn't fail a run.
- Track per-run variance, not just a single pass rate.
