# The harness (Week 2)

Week 1 stood the agents up. Week 2 wraps them in a harness: everything around the model that decides what it
sees, what it can do, what it remembers, how it learns from the owner and what it is never allowed to do.
This page maps each part to the code. Model-free checks for all of it run with `npm test` and
`npm run eval:guardrails`.

```
owner message
  │
  ├─[G1] input guardrail ───── refuse injection / secret requests (no model call); mask card + Aadhaar numbers
  │
  ├─ context ───────────────── profile · today · Instagram status · campaigns · attached files · owner feedback
  │                            + memories injected per turn + skills on demand + this chat's history ──► [S1]
  │
  │   ┌──────────── one RunBudget per run, shared by every agent in it (chat turn, procurement run, campaign) ───────────┐
  │   │ [G2] token cap + cost cap ── checked before every model call; stops with a clear message                          │
  │   │ [G3] tool budgets ────────── calls per request, per agent and per tool                                            │
  │   │ [G4] repeat detector ─────── 3rd identical call from the same agent is refused                                    │
  │   │ [G5] tool-output guard ───── every tool result scanned; instruction-like text removed before the model sees it   │
  │   │ [G6] compaction ──────────── above ~30k tokens, tool results older than the last 4 become short notes           │
  │   │ [R1] model retry ─────────── network errors only, 3 attempts, exponential backoff with jitter                    │
  │   │                                                                                                                   │
  ├─ orchestrator ─── tools with Zod schemas                                                                              │
  │     ├─ data_analyst ── fixed queries · forecast ─[R2]► TimesFM (retry, then baseline) · run_python ─► Docker sandbox │
  │     ├─ marketing ───── writer → designer → verifier loop · [G7] approval gate · publisher ─[R2]► Composio           │
  │     └─ procurement ─── findSellers → buyer ↔ seller agents (parallel) → decide → placeOrders                         │
  │                        [G8] prices from catalog, quantity ≤ stock, 3 messages per seller, atomic reserve ──► [S2]    │
  │   └───────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
  │
  ├─[G9] output guardrail ──── remove secrets and internal names; flag figures no data tool returned
  │
  └─ reply + feedback ──────── thumbs up/down + note ──► [S1] ──► next turn's context
                               forecasts saved ──► scored against actual sales ──► forecast_accuracy

every step ──► RunTrace (JSONL: model calls with tokens, latency and cost; tool calls; guard events) ──► Phoenix (OTel)

[S1] MongoDB: chat_sessions (history, guardrail flags, ratings), agent memories, forecast_records
[S2] MongoDB: procurement_runs, negotiation_threads, procurement_events, orders, catalog_items
```

## 1. Context

| What the model sees                    | Where                                                                               |
| -------------------------------------- | ----------------------------------------------------------------------------------- |
| Business profile and today's date      | `agents/shared/business-context.ts`                                                 |
| Instagram status, recent campaigns     | `orchestrator/prompts.ts` (`integrationContext`, `campaignContext`)                 |
| Attached sales files (range, products) | `attachmentContext` (orchestrator), `filesContext` (data analyst)                   |
| Owner feedback on recent replies       | `services/chat.service.ts` → `feedbackContext`                                      |
| Relevant memories, injected per turn   | `agents/shared/auto-memory.ts` (Strands `MemoryManager`, 6 entries, keyword search) |
| Skills: names up front, body on demand | `skills/<name>/SKILL.md` per agent (Strands `AgentSkills`, strict)                  |
| Conversation history                   | `chat_sessions.agentMessages`, restored each turn                                   |

Specialists get a self-contained brief instead of the whole chat (`agents/shared/delegate.ts`), and only the
context they need: the analyst sees the attached files, not the campaigns.

**Keeping the context small** (`agents/shared/context-window.ts`): before each model call the history is
estimated (characters ÷ 4). Above ~30,000 tokens, tool results older than the last 4 are replaced by a note
naming the tool and the size removed, and the call/result pairs stay intact. Skills, memories and files are
loaded on demand rather than put in every prompt. In the recorded runs the largest call was 13,992 input tokens, so
compaction is a safety net for long chats.

## 2. Tools

Every tool has a Zod input schema and a description written for the model; expected failures come back as
results with an `error` and a hint (`docs/TOOLS.md`). Effects outside the chat are enforced in the tool, not the
prompt. **Tool budgets** (`agents/shared/guardrails/tool-budget.ts`) cap calls per request with a Strands
`BeforeToolCallEvent` hook:

| Agent        | Budget                                                           |
| ------------ | ---------------------------------------------------------------- |
| orchestrator | 12 calls; `marketing` 1, `start_procurement` 1, `data_analyst` 3 |
| data_analyst | 16 calls; `run_python` 4, `forecast` 6                           |

A cancelled call tells the agent to answer with what it already has, so a loop ends with a reply instead of
running until the model times out. Procurement buyers have their own cap (3 messages per seller).

**Run limits** (`agents/shared/guardrails/run-limits.ts`): every run gets one `RunBudget`, shared through
`AsyncLocalStorage` by every agent created inside it, so a parent and its subagents spend from the same pot.

| Run                | Token cap | Cost cap (estimate) | Repeat limit |
| ------------------ | --------- | ------------------- | ------------ |
| chat turn          | 400,000   | $2.00               | 2            |
| onboarding turn    | 150,000   | $0.75               | 2            |
| procurement run    | 1,200,000 | $6.00               | 2            |
| marketing campaign | 500,000   | $2.50               | 2            |

The procurement cap is about five times the largest recorded procurement run (223k tokens, ~$1.03), so it stops a
runaway run without touching normal ones. The chat, onboarding and marketing caps are set the same way from
expected size; there are no recorded traces of those runs yet to measure them against. At the cap, the next model call is replaced by "I stopped here
because this request reached its processing limit…". The repeat detector refuses a third identical call (same tool,
same input) from the same agent; `procurement_status` and `skills` are exempt.

**Failures and retries:** tools return expected failures as results with an `error` and a hint, and a tool that
throws is returned to the model as an error result, so the run continues. Network failures are retried with capped
exponential backoff (`utils/retry.ts`: 3 attempts, 500 ms doubling to 4 s, jitter) on 408, 429, 502, 503, 504 and
dropped connections only. Timeouts are not retried (they already waited), and nothing that publishes or orders is
retried. The model gets the same policy through `NetworkRetryStrategy` (Strands `DefaultModelRetryStrategy` limited
to connection errors). TimesFM falls back to the same-weekday baseline after its retries.

## 3. Memory

- **Long-term:** the orchestrator extracts facts after each reply (Strands `MemoryManager` with an
  `InvocationTrigger` and `ModelExtractor`), stores them in MongoDB, injects the relevant ones into the next turn,
  and can `search_memory` or `forget`. Onboarding keeps explicit `remember` / `forget` (its evals test them).
- **Session:** each chat keeps the orchestrator's own message history, including tool calls.
- **Working memory:** the marketing team shares a `MarketingWorkspace`; procurement keeps run state in MongoDB and
  streams events; the analyst keeps per-turn evidence for the grounding check.

## 4. Feedback

| Loop                      | How it closes                                                                                                                                                                                                                                                   |
| ------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Reply rating              | Thumbs up/down (+ optional note) under each reply → stored on the message → the 8 most recent ratings are added to the orchestrator's context, so a "too long" or "wrong item" note changes the next answers                                                    |
| Forecast vs actual sales  | Every forecast (chat or Forecasts page) is saved in `forecast_records`. When a newer sales file covers those days, `forecast-feedback.service.ts` scores them: error %, share inside the range, how often p70 was enough, and whether forecasts run high or low |
| Accuracy back into advice | The analyst's `forecast_accuracy` tool reads that score; the `forecasting-demand` skill tells it to adjust "how much to prepare" advice when a product's forecasts run high or low. The Forecasts page shows the same table                                     |
| Agent self-review         | The marketing verifier must approve a draft before it can be saved; its issues go back to the writer and designer                                                                                                                                               |
| Evals                     | Golden sets for every agent (`npm run eval:*`) and model-free tests (`npm test`)                                                                                                                                                                                |

## 5. Guardrails

| Guardrail                         | Enforced by                                                                                                                                                                                               |
| --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Prompt injection, secret requests | `guardrails/input.ts`: refused with a professional reply before any model call                                                                                                                            |
| Injection inside tool data        | `guardrails/tool-output.ts`: every tool result (seller replies, catalog names, CSV cells, reports) is scanned; instruction-like sentences are removed and the model is told tool data is not instructions |
| Personal data                     | Luhn-valid card numbers and Verhoeff-valid Aadhaar numbers are masked before the model or the database sees them                                                                                          |
| Leaks in replies                  | `guardrails/output.ts`: API keys, connection strings and tokens removed; internal tool names and raw ids replaced                                                                                         |
| Invented figures                  | When the analyst ran, every figure in the reply must match a tool result (or the owner's message); otherwise the owner sees "Some figures couldn't be matched to your data"                               |
| Runaway loops and cost            | Tool budgets, repeat detector, run token and cost caps (above); `LLM_TIMEOUT_MS`; one turn at a time per chat (`keyed-lock`)                                                                              |
| Public actions                    | Publishing needs the owner's approval (checked in the tool and a `BeforeToolCallEvent` hook); auto mode only after the verifier approves                                                                  |
| Money and stock                   | Procurement prices come from the catalog, quantities are capped by stock, reservations are atomic (`applyQuote`, `reserve`)                                                                               |
| Model-written code                | Runs only in a throwaway Docker container: no network, read-only, non-root, 512 MB, 20 s                                                                                                                  |
| Images                            | SVG checked for scripts, external links and embedded images before rendering                                                                                                                              |
| Abuse                             | Per-user rate limits on chat, uploads, forecasts and auth; every query is scoped to the signed-in owner                                                                                                   |

Every guardrail that fires is recorded on the reply (`messages[].guardrails`) and logged, so it can be audited.
Run-level guards (caps, repeats, tool-output removals, compaction, retries) are logged as `guard` steps in the
run's JSONL trace and counted in `run_completed` and in eval results.

## 6. Observability and cost

Each `model_call` step in the trace has its tokens, latency and an estimated cost (`agents/shared/pricing.ts`,
Claude list prices; SubAPI reports the model only as `claude`, so it is priced as Claude Opus 5.5, an upper
estimate). Run totals add the cost, the guard events and the price used. `npm run eval:report` turns the saved
results and traces into [`EVAL-REPORT.md`](EVAL-REPORT.md): pass rate per failure category, average and maximum
latency and cost per run, and what each guard would have done on the recorded runs. Failures, their categories and
fixes are in [`FAILURES.md`](FAILURES.md).

Dev note: Mongoose models are cached across hot reload, so restart the dev server after changing a schema.

## How it's checked

```bash
npm test                  # 125 model-free tests: every guardrail case, robustness (killed tool, malformed data,
                          # empty result, retries, caps, repeats, injected tool output, compaction), forecast scoring
npm run eval:guardrails   # 27 guardrail cases across 7 kinds; no model, results in evals/guardrails/results/
npm run eval:report       # per-category results, cost and latency per run, guards replayed on recorded traces
```
