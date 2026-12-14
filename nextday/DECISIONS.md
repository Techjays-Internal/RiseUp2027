# Decisions

Newest first. Each entry is dated and states what was decided, what else was considered and why.

---

## 2026-12-17: Harness hardening: run caps, retries, tool-output scanning, compaction, cost per step

Prompted by the Week 2 receipt (42/100, `docs/bootcamp/week-2-receipt.json`). All of it is model-free to check.

- **Run token and cost cap.** One `RunBudget` per run (chat turn, procurement run, campaign), shared through
  `AsyncLocalStorage` so subagents spend from the parent's pot. It is checked in a `BeforeModelCallEvent` hook;
  setting `event.cancel` to a message makes Strands return that message as the agent's reply, so the run ends
  cleanly instead of throwing. _Considered:_ a per-agent cap (misses fan-out: procurement runs up to 20 agents);
  Strands `agent.cancel()` (ends with `stopReason: cancelled` and no text for the owner).
- **Repeat detector.** A third identical call (same tool, same canonical JSON input) from the same agent is refused.
  _Trade-off:_ identical-input polling is legitimate for `procurement_status`, so it is exempt.
- **Retries.** Capped exponential backoff with jitter for connection errors and 408/429/502/503/504 only. Model
  calls retry only on connection errors (the request never reached SubAPI, so nothing is billed twice); timeouts
  are not retried because they already waited the full `LLM_TIMEOUT_MS`; publishing and ordering are never retried
  because they are not idempotent. _Considered:_ the SDK default (6 attempts, 4 s to 240 s): far too slow for a chat
  turn, and it retries throttling, which SubAPI advises against.
- **Tool results are untrusted.** The injection patterns that already guard the owner's message now also scan every
  tool result (`AfterToolCallEvent`); instruction-like sentences are removed and a note is added. _Trade-off:_ a
  regex can miss a novel phrasing; it costs no model call and is tested for false positives on real data.
- **Compaction.** Above ~30k estimated tokens, tool results older than the last 4 become short notes. _Considered:_
  Strands `SlidingWindowConversationManager` (already the default, but it trims only after the model reports a
  context overflow) and `SummarizingConversationManager` (an extra model call per compaction).
- **Cost per step.** A price table (Claude list prices) adds `costUsd` to each `model_call` and to run totals.
  SubAPI reports the model only as `claude`, so cost is priced as Claude Opus 5.5 and labelled an estimate.

**Measured effect** (`npm run eval:report`, replaying the 28 recorded procurement traces: 710 model calls, 407
tool calls; details in `docs/EVAL-REPORT.md`):

| Guard                         | Would have fired                      | Headroom                                                 |
| ----------------------------- | ------------------------------------- | -------------------------------------------------------- |
| Run cap (1.2M tokens / $6)    | 0 of 28 runs                          | largest run 223,170 tokens, ~$1.03                       |
| Compaction (~30k tokens)      | 0 of 710 calls                        | largest call 13,992 input tokens                         |
| Tool-output injection scan    | 0 of 407 results (no false positives) | catches all 3 injected probes in the golden set          |
| Repeat detector (2 per agent) | 0                                     | the most repeated call ran once per seller               |
| Retries                       | no tool errors recorded               | 3 attempts in tests; TimesFM still falls back afterwards |

Average procurement golden-set case: 43.7 s, 92.6k tokens, ~$0.41; a full 13-case run costs ~$4.92. So these
guards cost nothing on normal runs today; they bound the worst case. Model-backed runs that exercise them (marketing,
data analyst, the two new procurement cases) have not been run yet.

## 2026-12-11: Optimizer matches reworded item names (found by the golden set)

- **What happened:** the first real run of the procurement golden set scored 12/13. In
  `shortage-across-sellers` the buyer agent asked for "Besan (gram flour)", the seller agent quoted 60 kg under
  that name, and the deterministic optimizer, which matched quote lines to the purchase list by exact
  normalised name, reported besan as "No seller quoted this item."
- **Decision:** keep the agents free to phrase requests naturally and make the code tolerant:
  `listKeyFor` maps a quoted request name to the list item whose words it contains, preferring an exact match,
  then the most specific item, and leaving ambiguous names unmatched. Unit tests cover exact, more specific
  ("Milk powder" vs "Milk"), reworded and ambiguous names.
- **Why not fix the prompt:** a prompt rule ("repeat item names exactly") would make the failure rarer, not
  impossible; the optimizer is the step that must be correct every time.
- **Result:** the re-run passed 13/13.

## 2026-12-11: The harness (Week 2): guardrails in code, two feedback loops

- **Decision:** guardrails run as deterministic code around the agents (`agents/shared/guardrails/`), not as
  extra model calls: an input check (prompt injection, secret requests, card/Aadhaar masking), an output check
  (secrets, internal names, figures not returned by a data tool) and per-request tool budgets via a Strands
  `BeforeToolCallEvent` hook. Feedback closes two loops: reply ratings go into the orchestrator's context, and
  saved forecasts are scored against actual sales and fed back to the analyst through `forecast_accuracy`.
- **Options considered:** (1) an LLM classifier on every message and reply; (2) Strands/Bedrock guardrail
  services; (3) deterministic checks plus the existing in-tool enforcement (chosen).
- **Why:** an LLM classifier doubles model calls on every turn and can itself be talked round; Bedrock
  Guardrails needs AWS, while this app runs on a local OpenAI-compatible gateway. Pattern checks are cheap,
  testable without a model (18 eval cases, also run by `npm test`), and the high-stakes rules (approval,
  prices, stock, sandbox) were already enforced inside tools.
- **Trade-offs:** pattern-based injection detection misses paraphrases, so the tool-level rules remain the real
  defence and the input check is a first filter. The grounding check flags rather than blocks, because the
  orchestrator may legitimately add two figures together; the owner sees a notice instead of a silent change.
  Numbers up to 10, years, dates and times are ignored to avoid false alarms.
- **Feedback design:** only the 8 most recent ratings are injected, as short quotes, to keep the prompt small.
  Forecast scores use error as a share of actual sales (stable when some days sell 0), the share inside the
  80% range, and how often p70 was enough, because "how much to prepare" is what the owner acts on.

## 2026-12-11: Chat analysis with TimesFM and a Docker sandbox (port of the Python data analyst)

- **Decision:** port the Python chat analyst as a `data_analyst` specialist under the orchestrator, with the same
  tools: fixed, deterministic queries; `forecast` on the existing TimesFM service; and `run_python` in the same
  throwaway Docker sandbox image for charts and ad-hoc analysis. Charts are matplotlib PNGs stored in
  `chat_charts`.
- **Options considered:** (1) a `make_chart` tool that draws interactive React charts from tool numbers, no
  Docker; (2) the Docker `run_python` sandbox as in Python (chosen by the owner); (3) running Python in-process.
  Option 3 was ruled out: model-written code must not run on the app server.
- **Trade-offs:** the sandbox needs Docker and a built image, and charts are static images, but it answers
  anything pandas can (cross-file comparisons, rolling averages, custom date logic) and matches the Python app.
  The fixed tools stay first choice so common questions don't depend on the sandbox.
- **Not ported:** the Data Cleaner agent. Upload cleaning is rule-based (`sales-table.ts`): loose column matching,
  several date formats with day-first/month-first detected per column, and gaps filled with 0. A file it can't
  read is rejected with the reason, instead of an agent rewriting it.
- **Specialist rather than tools on the orchestrator:** it keeps the orchestrator's prompt small and matches the
  folder hierarchy. It costs one extra model hop per data question.

## 2026-12-11: How agents are evaluated: code checks first, an LLM judge second, no embeddings

- **Decision:** every golden set grades with deterministic code checks (facts, prices, sellers, limits, which
  tools ran, outcomes). An LLM judge on SubAPI answers fixed yes/no questions only where code can't
  (tone, an implied exclusion, the caption's language). Embedding similarity is not used for grading.
- **Options considered:** (1) embedding similarity to a reference answer; (2) an LLM judge for everything;
  (3) code checks plus a narrow judge (chosen).
- **Why not embeddings:** similarity measures "about the same topic", not "correct". "Combo ₹60" and
  "Combo ₹80", or "includes vadai" and "doesn't include vadai", embed almost the same, and those are
  exactly the failures that matter. Many different captions are correct, so closeness to one reference
  also penalises good answers. It would also need an embeddings API or model that SubAPI doesn't provide.
- **Why not a judge for everything:** judges are slower, cost tokens and can be talked round by
  confident text; prices and policy rules are checked exactly in code.
- **Marketing eval storage:** the marketing team now takes a `MarketingPorts` object (posts, notifications,
  publishing), like procurement. The app uses MongoDB and Composio; the eval uses memory with publishing
  stubbed, so a run can never post to Instagram.

## 2026-12-11: Architecture reflection on Strands (after porting procurement)

What the framework made easy, concretely:

- **Hooks instead of wrappers.** One `BeforeToolCallEvent` hook cancels the Instagram publish tools unless the
  post is approved, enforcing the rule in code without touching the prompt. The per-step trace
  (`run-trace.ts`) is four hooks: `BeforeModelCallEvent` / `AfterModelCallEvent` for latency, stop reason and
  requested tools, `ModelStreamUpdateEvent` for token usage, `Before/AfterToolCallEvent` for each tool's input,
  result and latency. The campaign activity timeline uses the same hooks.
- **Agent Skills.** `AgentSkills` loads `SKILL.md` folders with strict validation; the model sees only names
  and descriptions until it needs one. Prompts stayed short and the procedures (quoting, requesting quotes,
  delegating) are versioned as files next to each agent.
- **`tool()` with Zod.** The same Zod schemas validate model input and API input; bad arguments go back to
  the model as an error result automatically.
- **Cancellation.** `invoke(…, { cancelSignal })` made the campaign Stop button a few lines.
- **`McpClient`.** Composio's Instagram tools became Strands tools with one client and a tool filter.
- **`MemoryManager`.** Automatic memory is configuration on a store: `extraction` (when and how to save) and
  `injection` (what to put in front of the model) instead of hand-written memory tools and prompt plumbing.

What got in the way:

- **No dynamic fan-out.** `Graph` edges are static and nodes must be agents, so "one buyer agent per
  seller, four at a time" (LangGraph `Send`) couldn't be a graph. The pipeline is plain functions with a
  `Promise` pool. It is simpler to test, but there is no built-in graph trace or checkpointing for it.
- **Usage isn't on the after-model event.** `AfterModelCallEvent` carries the message but not tokens; usage
  arrives only as a `modelMetadataEvent` inside `ModelStreamUpdateEvent`, so the trace has to stitch the
  two together per call.
- **MCP instrumentation.** The client adds tracing metadata to MCP requests, which Composio's endpoint
  rejected; it had to be turned off (`disableMcpInstrumentation`).
- **Provider assumptions.** The OpenAI provider expects OpenAI-style `tool_calls`. Through the SubAPI gateway
  Claude sometimes made native tool calls instead (wrapped arguments, strings for booleans and arrays). The
  fix had to go into the gateway (`nativeToolCalls`, `coerceToSchema`), not the SDK.
- **Skill activation costs a round trip.** Each skill is a `skills` tool call before the real work, one
  extra model call per agent per run. For the seller agent (short-lived, one job) that is a noticeable share
  of the tokens.
- **Memory triggers assume a long-lived agent.** Agents here are rebuilt every chat turn from stored
  history, so `IntervalTrigger({ turns: 5 })` would never fire. `InvocationTrigger` plus an explicit `flush()`
  after the reply works. `MemoryManager` has no delete, so `forget` stays a custom tool.

## 2026-12-11: Automatic memory for the orchestrator

- **Decision:** the orchestrator uses Strands `MemoryManager` with a MongoDB-backed store
  (`OwnerMemoryStore`): `extraction: { trigger: InvocationTrigger, extractor: ModelExtractor }` saves durable
  facts after every turn; `injection: { trigger: "userTurn" }` adds the most relevant memories (with ids);
  `search_memory` is on; the add tool is off. `forget` stays a custom tool.
- **Options considered:** (1) keep the explicit `remember` tool (the model must decide to save; it often
  forgets mid-task); (2) `IntervalTrigger` every N turns (never fires because agents are rebuilt per turn);
  (3) `InvocationTrigger` + flush after the reply (chosen).
- **Trade-offs:** one extra model call per chat turn for extraction; it runs after the reply is sent
  (`after()`), so the owner doesn't wait. Duplicates are skipped in the store. Onboarding keeps `remember`
  because its eval checks that tool.

## 2026-12-11: Procurement port: functions for the pipeline, agents only where judgement is needed

- **Decision:** port the Python LangGraph procurement swarm as is (same nodes, prompts, matching,
  optimizer, events, collections). The four graph nodes are TypeScript functions in
  `subagents/procurement/agent.ts`; the buyer and seller are Strands agents in nested `subagents/` folders,
  matching the marketing hierarchy.
- **Options considered:** (1) a Strands `Swarm` of buyer and seller agents (hands control between agents;
  no parallel per-seller fan-out and no deterministic decide step); (2) a Strands `Graph` (static edges, so
  the seller count must be known up front); (3) functions plus agents (chosen).
- **Trade-offs:** the optimizer and order placement are exact and unit-tested without a model; storage is a
  port, so the same code runs on MongoDB in the app and in memory in the CLI, evals and tests. Cost: no
  framework-level checkpointing, so a server restart marks running runs as failed (as in Python).
- **Guards in code:** prices always come from the catalog (`applyQuote`), quantity is capped at stock,
  buyers get at most 3 messages, and stock is reserved atomically before an order exists.
- **Uploads are CSV only.** Python also read `.xlsx`; that needs a new dependency, which wasn't approved.

## 2026-12-11: Agent framework for the Nextday web app: AWS Strands Agents (TypeScript)

**Context.** Week 1 shipped Nextday as a Python FastAPI + LangGraph backend with a React frontend. The
grader couldn't run it (Docker, a gateway, sign-up). The rebuild is one Next.js app, so the framework has to
run in TypeScript inside Next.js route handlers and background tasks.

**Shortlist.**

|                                    | LangGraph (Python)          | AWS Strands Agents (TypeScript)                                 | OpenAI Agents SDK (TypeScript)         |
| ---------------------------------- | --------------------------- | --------------------------------------------------------------- | -------------------------------------- |
| Runs in the Next.js process        | No: separate Python service | Yes                                                             | Yes                                    |
| Parallel fan-out per seller        | `Send` + reducer, built in  | Plain code (`Graph` edges are static)                           | Plain code                             |
| Hooks on model and tool calls      | Callbacks; less granular    | Typed hook events (before/after model and tool, stream updates) | Tracing processors; guardrails         |
| Skills / progressive instructions  | Hand-rolled                 | `AgentSkills` plugin                                            | Hand-rolled                            |
| MCP tools (Composio Instagram)     | Adapters                    | `McpClient` built in                                            | Built in                               |
| Memory                             | Checkpointer + custom store | `MemoryManager` with pluggable stores                           | Sessions; long-term memory hand-rolled |
| OpenAI-compatible gateway (SubAPI) | Yes                         | Yes (`OpenAIModel`, `api: "chat"`)                              | Yes, but tuned for the Responses API   |

**Spike 1: LangGraph, Python (2026-12-04, `backend/app/agents/`).** Built onboarding, data cleaner, demand
planner and the procurement swarm: a `StateGraph` `find_sellers → Send(negotiate) per seller → decide →
place_orders` with a MongoDB checkpointer and persistent buyer/seller threads. What worked: `Send` made the
fan-out one line, and checkpoints let threads resume. What hurt: a second runtime and service to deploy
beside the web app, state schemas and reducers duplicated in Pydantic and TypeScript, and the result
couldn't be run by a grader in one command.

**Spike 2: Strands, TypeScript (2026-12-10 to 2026-12-11, this app).** Ported onboarding (with its eval),
built the marketing hierarchy (orchestrator → marketing → writer, designer, verifier, publisher with
Composio MCP) and then ported procurement. What worked: everything is in one process and type system;
hooks gave the live activity timeline, approval guard and per-step traces; skills kept prompts small; the
CLI and evals import the same agent code. What hurt: listed in the reflection above (no dynamic fan-out,
usage stitching, MCP metadata, gateway tool-call quirks).

**Decision.** AWS Strands Agents (TypeScript). The deciding factors were running inside the Next.js app
(one command to run, one codebase to grade), hooks for enforcement and tracing, and `AgentSkills`. The
OpenAI Agents SDK was shortlisted but not spiked: its handoff model fits a single chat well, but the app needs
hierarchical delegation with code-enforced gates, and Strands already covered that in spike 2.

**Trade-offs accepted.** No `Send`-style fan-out or graph checkpointing (replaced by small, tested
functions); a younger SDK whose provider and MCP layers needed work-arounds.

## 2026-12-11: Raw loop: what was tedious without a framework

`raw-loop/quote-loop.ts` does the seller's quoting job with `fetch` only (model call → tool calls → results →
repeat, max 8 steps). Writing it, the parts a framework normally handles:

- **Schemas twice.** Tool parameters are hand-written JSON Schema; nothing ties them to the TypeScript
  types or validates the model's arguments, so every handler has to defend itself (`lines must be an array`).
- **Message bookkeeping.** The assistant message with `tool_calls` must be echoed back exactly, then one
  `tool` message per call id, in order. Getting one id wrong breaks the next request.
- **Arguments are strings.** `function.arguments` is JSON text that may be invalid or, through the gateway,
  shaped differently (wrapped in `{name, arguments}`, `"true"` instead of `true`). Parsing and coercing is
  manual; this exact problem showed up in the Strands app and had to be fixed in SubAPI.
- **Stopping.** Max steps, "no tool calls means done" and what to return when the limit is hit are all
  decisions made by hand.
- **Observability.** Tokens and latency are printed by hand per step; there are no spans, no hooks and no
  way to block a tool call without editing the loop.
- **No skills, memory, cancellation or concurrency limits.** Each would be another hand-written layer.

The loop is useful as a reference for what the SDK does per step; everything else in the app uses Strands.

## 2026-12-04: Week 1 (Python): LangGraph over CrewAI

Recorded at the time in the README ("Framework choice: LangGraph, not CrewAI", now in its appendix on the earlier Python version). Summary:
Nextday's agents are LLM steps wrapped in deterministic code (data cleaning, forecasting, a parallel
seller fan-out, persistent chat threads), which matches LangGraph's explicit state, nodes and edges better
than CrewAI's role-based crews. The OpenAI Agents SDK and AutoGen were considered briefly. Superseded for the
web app by the 2026-12-11 decision above.
