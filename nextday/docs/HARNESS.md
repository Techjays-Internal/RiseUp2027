# The harness (Week 2)

Week 1 stood the agents up. Week 2 wraps them in a harness: everything around the model that decides what it
sees, what it can do, what it remembers, how it learns from the owner and what it is never allowed to do.
This page maps each part to the code. Model-free checks for all of it run with `npm test` and
`npm run eval:guardrails`.

```
owner message
  │
  ├─ input guardrail ─────── refuse prompt injection / secret requests (no model call); mask card and Aadhaar numbers
  │
  ├─ context ─────────────── profile · today · Instagram status · recent campaigns · attached files · owner feedback
  │                          + memories injected per turn + skills loaded on demand + this chat's history
  ├─ orchestrator ────────── tools with Zod schemas, per-turn tool budget
  │     ├─ data_analyst ───── fixed queries · TimesFM forecast · forecast_accuracy · Docker sandbox (run_python)
  │     ├─ marketing ──────── writer → designer → verifier loop, approval gate, publisher
  │     └─ procurement ────── deterministic pipeline, buyer ↔ seller agents, prices and stock enforced in code
  │
  ├─ output guardrail ────── remove secrets and internal names; flag figures no data tool returned
  │
  └─ reply + feedback ────── thumbs up/down with a note → fed into the next turn's context
                             forecasts saved → scored against actual sales when newer data arrives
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

| Guardrail                         | Enforced by                                                                                                                                                                 |
| --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Prompt injection, secret requests | `guardrails/input.ts`: refused with a professional reply before any model call                                                                                              |
| Personal data                     | Luhn-valid card numbers and Verhoeff-valid Aadhaar numbers are masked before the model or the database sees them                                                            |
| Leaks in replies                  | `guardrails/output.ts`: API keys, connection strings and tokens removed; internal tool names and raw ids replaced                                                           |
| Invented figures                  | When the analyst ran, every figure in the reply must match a tool result (or the owner's message); otherwise the owner sees "Some figures couldn't be matched to your data" |
| Runaway loops                     | Tool budgets (above); `LLM_TIMEOUT_MS`; one turn at a time per chat (`keyed-lock`)                                                                                          |
| Public actions                    | Publishing needs the owner's approval (checked in the tool and a `BeforeToolCallEvent` hook); auto mode only after the verifier approves                                    |
| Money and stock                   | Procurement prices come from the catalog, quantities are capped by stock, reservations are atomic (`applyQuote`, `reserve`)                                                 |
| Model-written code                | Runs only in a throwaway Docker container: no network, read-only, non-root, 512 MB, 20 s                                                                                    |
| Images                            | SVG checked for scripts, external links and embedded images before rendering                                                                                                |
| Abuse                             | Per-user rate limits on chat, uploads, forecasts and auth; every query is scoped to the signed-in owner                                                                     |

Every guardrail that fires is recorded on the reply (`messages[].guardrails`) and logged, so it can be audited.

## How it's checked

```bash
npm test                  # 91 model-free tests, including every guardrail case and the forecast scoring
npm run eval:guardrails   # 18 guardrail cases (input, output, tool budget); no model, results in evals/guardrails/results/
```
