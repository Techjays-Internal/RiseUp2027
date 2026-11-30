# Decisions

## 2026-12-01: Agent framework: LangGraph (via LangChain 1.x `create_agent`)

### What this product needs from a framework
1. **Tool calling with validated inputs.** Cart, order, review and stats tools all read or write SQLite.
2. **Conversation state per customer.** The cart and chat history have to survive across turns, one thread per
   browser session.
3. **Few model calls.** Every call through my gateway (subAPI) takes about 7s, so the framework must not add
   hidden planning or extra round trips.
4. **An OpenAI-compatible model client.** subAPI exposes `/v1/chat/completions`, and week 3 swaps models.
5. **Step-by-step visibility** (trace) and **tools I can test without the model.**
6. **Python,** because the rest of the stack is FastAPI and SQLite.

### Options compared

| Need | LangGraph | CrewAI | OpenAI Agents SDK |
|---|---|---|---|
| 1. Tool calling | `@tool` builds the schema from type hints and docstring | Tools exist, but they are attached to role-based "agents" in a crew | `@function_tool`, clean |
| 2. Per-session state | Checkpointer (`InMemorySaver`) keyed by `thread_id`, built in | Crew memory is aimed at multi-agent tasks, not a per-customer chat | `Session` objects; fine |
| 3. Few model calls | One ReAct loop: model, tools, model. Nothing hidden | Crews add manager and role prompts, which means more calls at ~7s each | Lean, but handoffs and guardrails add calls if used |
| 4. Any OpenAI-compatible endpoint | `ChatOpenAI(base_url=...)` works with subAPI | Works through LiteLLM | Works with subAPI, but only through `OpenAIChatCompletionsModel` (its default is the Responses API) *(tested in Spike 3)* |
| 5. Trace, testable tools | Callback handlers on every model and tool event. The `ToolNode` exposes tools by name for direct tests | Verbose logs, less structured | `RunHooks` gives per-step events. Built-in tracing uploads to OpenAI by default, so I had to turn it off *(tested in Spike 3)* |
| Room to grow | Explicit graph if I need fixed steps later (kitchen → delivery hand-off, week 2 guardrails) | Strong for "team of roles", which I don't need | Good for handoffs between agents |

CrewAI was compared from its docs only: a role-based crew doesn't fit a one-customer chat, and it adds prompts at
~7s per call. The other three approaches were built and run against the same question.

### Spikes (same question, same model, same read-only tools)
Question: *"Why are Whitefield customers unhappy?"* · model `claude/haiku` through subAPI · run 2026-12-04.
Each run's full trace is saved in `spikes/runs/`.

| Spike | Code | Model steps | Tool calls | Time | Found Whitefield after 9pm (67 min, 100% late) | Ignored injection reviews |
|---|---|---|---|---|---|---|
| 1. Hand-written loop, no framework | `raw_loop.py` | 2 | 3 | ~22s | ✓ | ✓ |
| 2. LangGraph `create_agent` (production prompt) | `agents/review_agent.py` | 5 | 9 | 93s | ✓ and verified against 40 orders | ✓ |
| 3. OpenAI Agents SDK | `spikes/openai_agents_spike.py` | 2 | 3 | 22.6s | ✓ | ✓ |

What the numbers show:
- **The framework adds almost nothing to latency.** Every tool call takes under 100ms. Every model call takes
  7–14s, whichever framework makes it. Total time depends only on how many model hops the prompt causes.
- **LangGraph took longer because its prompt asks for more,** not because of LangGraph. My production prompt makes
  the agent check `get_order_details` for 40 orders and create 5 action items. The two lighter spikes skipped
  that, and both admitted they hadn't checked the order records. That verification is the point of the product,
  so the extra hops are worth it.
- **Spike 1 vs Spikes 2 and 3** shows what a framework saves me (listed under "What was tedious" below).
- **Spike 2 vs Spike 3: both work.** The Agents SDK was just as lean. LangGraph won on needs 2, 4 and 5:
  - **Per-thread memory** is already wired into the order chat.
  - **No special model class** is needed for subAPI.
  - **Tracing stays local.**
  - **The SDK's Python package is also called `agents`.** That clashed with my `agents/` folder, so the spike has to
    live in `spikes/` and load my tools by file path.

### Decision
**LangGraph.** It met all six needs. It adds no extra model calls compared with the raw loop, which matters most at
~7s a call. Conversation memory and step limits come built in rather than hand-written.

### What was tedious to hand-roll in the raw loop (Spike 1)
- **JSON schema for every tool, written by hand.** It duplicates the function signature and drifts from it.
  `@tool` generates it.
- **Message bookkeeping.** The assistant message carrying `tool_calls` must be appended *before* the tool results,
  and every result must carry the matching `tool_call_id`. Get the order wrong and the API rejects the request.
- **Error paths.** Bad JSON arguments, unknown tool names and tool exceptions all have to be caught and fed back
  to the model as text, or the loop crashes.
- **Stopping.** A max-steps guard and a "no tool calls means final answer" check.
- **Memory.** Nothing persists between questions. Per-customer threads would mean building my own store keyed by
  session.
- **Tracing.** Timing and token counts had to be printed by hand at each step.

## 2026-12-04: Reflection after week 1

### What LangGraph made easy
- **Tools.** The tool definitions are ordinary Python functions. Input validation lives inside the tool (item on
  the menu, quantity 1–20, zone allowed, 10-digit phone) and doubles as a guardrail, because subAPI does not
  validate tool arguments.
- **Memory.** One `thread_id` per browser session gives each customer their own conversation. A new review report
  gets a fresh thread so it re-reads the latest data.
- **Trace.** One callback handler (`llm.py`) logs every model call and tool call with latency and tokens.
- **Testing.** Tools can be pulled out of the compiled graph (`agent.nodes["tools"].bound.tools_by_name`), so 7 of
  the 13 golden cases run with no model at all.

### What got in the way
- **API churn.** LangChain 1.x moved the agent constructor (`langgraph.prebuilt.create_react_agent` →
  `langchain.agents.create_agent`), so most tutorials and examples are out of date.
- **Callback scoping is subtle.** A handler on the model only sees model events. Tool events only reach handlers
  passed in the run `config`. Passing both made every model call log twice until I de-duplicated by `run_id`.
- **No control over the final message.** The review agent sometimes ended with a recap of its tool calls instead
  of the report. That was fixed in the prompt ("your FINAL message must contain the complete answer"), not in the
  framework.
- **Latency is the model, not the framework.** About 7s per call through subAPI, so a full review report takes
  about 90s. The real optimisation was fewer hops: the menu goes in the system prompt instead of a `get_menu` tool.

### What I'd change
- **Fixed steps as an explicit `StateGraph`.** The kitchen → delivery hand-off and the week 2 guardrails are fixed
  steps, not decisions, so they belong in a graph rather than an LLM loop.
- **Separate tool budgets per agent.** The review agent has five tools but rarely needs more than three hops.
  Limiting it would cut the 90s report time.
