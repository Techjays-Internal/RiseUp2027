# Architecture

The whole system on one page: what runs where, how one shopper message flows through it, and where each
harness part sits. Why each choice was made is in [DECISIONS.md](../DECISIONS.md).

## 1. System

```mermaid
flowchart LR
    subgraph Browser
      SP["Store page<br/>web/index.html · app.js<br/>chat + MCP Apps host"]
      TP["Trace page<br/>web/trace.html · trace.js"]
    end
    subgraph Server["FastAPI · app/main.py"]
      API["/api/chat · /api/traces · /api/topology<br/>card proxy endpoints"]
      AG["ShoppingAgent<br/>app/agent.py (LangGraph)"]
      H["Harness<br/>harness.py · context.py · memory.py"]
      TR["Tracing<br/>tracing.py · trace_callback.py"]
      MCP["Commerce MCP server · /mcp<br/>mcp_server/server.py + ui/ cards"]
    end
    ST[("store.py<br/>2,000 products · cart · orders")]
    FS[("memory/ (files)<br/>checkpoints.pkl · store.json<br/>&lt;user&gt;/profile.json · episodes.json · chat_log.json")]
    PB[("prompts/<br/>*.txt · playbooks.json")]
    LLM["LLM<br/>subAPI / Anthropic / OpenAI"]
    TD[("traces/&lt;id&gt;.json")]
    LS["LangSmith (optional)"]

    SP -- "message / yes-no" --> API --> AG
    AG <--> H
    AG -- "tools/call" --> MCP --> ST
    MCP -. "ui:// card" .-> SP
    SP -- "card button (no LLM)" --> API
    AG --> LLM
    H <--> FS
    H --> PB
    ST <--> FS
    AG -. callbacks .-> TR --> TD
    TR -. live spans .-> TP
    AG -. runs .-> LS
```

| Piece | Built with | Where |
|---|---|---|
| Agent graph (planner, handoff, 4 specialists) | LangGraph `StateGraph` + `create_react_agent` | `app/agent.py` |
| Harness: budget, tool hardening, guardrails, `mark()` | plain Python, one contextvar per turn | `app/harness.py` |
| Context builder | plain Python | `app/context.py` |
| Memory + checkpointer on disk | JSON files + pickled `InMemorySaver` | `app/memory.py` |
| Store tools + UI cards | MCP Python SDK with MCP Apps | `mcp_server/` |
| Web page + API | FastAPI, plain HTML/JS | `app/main.py`, `web/` |
| Trace | LangChain callbacks → spans → JSON / page / CLI | `app/trace_callback.py`, `app/tracing.py` |

## 2. The agent graph (plan + handoff)

```mermaid
flowchart LR
    START([shopper message]) --> PL["planner<br/>1 small LLM call<br/>→ steps + facts"]
    PL --> HO{"handoff<br/>next step?"}
    HO -- step n --> D["discovery"]
    HO -- step n --> O["orders"]
    HO -- step n --> S["support"]
    HO -- step n --> G["general"]
    D & O & S & G --> HO
    HO -- "no steps left" --> END([reply = joined step replies])
```

- **Planner** (`prompts/planner.txt`, small model): returns JSON `{"steps":[{"agent","task"}…], "facts":{…}}`, at most 3 steps; consecutive steps for the same agent are merged; a bad plan falls back to `general`.
- **Handoff**: stores the finished step (agent + reply) in `done`, pops the next one into `current`. Each specialist sees its task and what earlier steps already did, so it doesn't repeat them.
- **Specialists**: ReAct agents (LLM ⇄ tools) limited to their own tools:

| Agent | Handles | Tools |
|---|---|---|
| discovery | find, recommend, compare, add | `search_products`, `get_product_details`, `compare_products`, `add_to_cart` |
| orders | cart, checkout, tracking | `view_cart`, `add_to_cart`, `remove_from_cart`, `checkout`, `list_orders`, `get_order_status` |
| support | returns, policies | `list_orders`, `get_order_status`, `check_return_eligibility`, `get_store_policy` |
| general | greetings, help | none |

State: `messages`, `intent`, `plan`, `current`, `done`, checkpointed per chat (`thread_id = session_id`).

## 3. The harness around one turn

```mermaid
flowchart TB
    M([shopper message]) --> R{"paused on a<br/>confirmation?"}
    R -- "yes / no" --> RES["resume the paused tool call<br/>guardrail: confirmed / declined"]
    R -- "no" --> P
    subgraph TURN["one turn · Run (budget counters, tool log, cost)"]
      P["Planner"] --> CB1["Context builder<br/>(planner view)"]
      P --> MEMW["Memory write guard → profile.json"]
      P --> HO["Handoff"]
      HO --> SPEC["Specialist"]
      SPEC --> CB2["Context builder before every LLM call<br/>retrieve → rank → resolve → assemble"]
      CB2 --> BUD1["Budget: LLM calls / cost cap<br/>(wrap-up call, then stop)"]
      BUD1 --> LLMC["LLM call"]
      LLMC -- tool call --> TW
      subgraph TW["Tool wrapper (MCPToolbox._wrap)"]
        direction TB
        B2["Budget: tool-call cap · loop check"] --> V["Tool hardening: JSON-schema check"]
        V --> C["Guardrail: confirm writes (interrupt)"]
        C --> X["Tool hardening: timeout · retries (reads) · shape check · error envelope"]
        X --> U["Guardrail: untrusted output<br/>(compact · injection removed · wrapped)"]
      end
      TW --> SPEC
    end
    SPEC --> OUT["Reply"]
    OUT --> GR["Guardrail: grounding check"]
    GR --> EP["Memory: episode saved · checkpoint flushed"]
```

| Harness part | Where in code | Acts when | Trace outcomes |
|---|---|---|---|
| **Plan + handoff** | `agent.py` planner/handoff nodes | every turn | `acted` (plan, handoff), `fail` (fallback) |
| **Context builder** | `context.py` `ContextBuilder` via `pre_model_hook` | before every LLM call | `pass`, `acted` (history trimmed or summarised) |
| **Memory** | `memory.py` `Memory`, `FileSaver`; `agent.py` `retrieval_gate`, `consolidate` | retrieval gate after the planner; facts saved by planner; recall in context; episode + chat log at end; consolidation every 6 exchanges | `pass`, `acted` |
| **Budget** | `harness.py` `before_llm_call`, `count_tool_call`, `loop_check` | each LLM/tool call | `pass`, `acted` (wrap-up), `blocked`, `stop` |
| **Tool hardening** | `harness.py` `validate`, `call_with_retries`, `malformed`, `error` | each tool call | `pass`, `retry`, `blocked`, `acted`, `fail` |
| **Guardrail** | `agent.py` `confirmation`, `harness.py` `untrusted`, `grounding`, `memory.py` guard | writes, every tool result, reply, memory write | `acted` (asked), `pass`, `blocked`, `fail` |

### Limits (env, defaults)
`MAX_LLM_CALLS=10` · `MAX_TOOL_CALLS=8` · `MAX_COST_USD=0.15` per turn (list-price estimate) · loop: 2nd identical
call blocked, 3rd stops · `TOOL_TIMEOUT_S=8` · `TOOL_RETRIES=2` (reads only) · `CONTEXT_TOKENS=2500` ·
`CONTEXT_TURNS=3` · `MAX_STEPS=40` graph backstop.

### Confirmation flow (writes)

```mermaid
sequenceDiagram
    participant S as Shopper
    participant A as Agent (orders / discovery)
    participant W as Tool wrapper
    participant M as MCP server
    S->>A: "add the first one"
    A->>W: add_to_cart(id, 1)
    W->>W: schema ok · id exists · budget ok
    W-->>S: interrupt: "Add 1 × Redragon K552 ($48.99 each) to your cart?"
    Note over A,W: graph paused, checkpoint saved to disk
    S->>W: "yes"  (Command(resume=true))
    W->>M: tools/call add_to_cart
    M-->>W: cart
    W-->>A: untrusted(cart)
    A-->>S: "Added…" + cart card
```

"no" tells the model the write was NOT done and not to retry, so it tells the shopper it was cancelled. Any other reply
cancels the pending write and is planned as a new message. Card buttons call tools directly and skip this.

## 4. Context builder

| Step | What it does |
|---|---|
| retrieve | session messages · semantic facts (`profile.json`) and episodic recall (`episodes.json`), both only if the retrieval gate is open; episodes then must share a word with the message, or any recent one if the message refers to the past · procedural playbooks (`playbooks.json`) and skills (`skills/*/SKILL.md`), always · latest product list · handoff task |
| rank | playbooks and skills by agent + trigger-word fit (top 4, two always on); past sessions by overlap with the question, then recency (top 2) |
| resolve | a price in the message overrides the stored `budget_max`; the latest tool result beats older history |
| assemble | static system prompt (cached prefix) → `<context>` block → last 3 turns (old tool output cut to 400 chars) → current turn; older turns as one-line summaries; under `CONTEXT_TOKENS` |

## 5. Memory on the file system

```text
memory/                       (MEMORY_DIR; evals use evals/.memory)
  checkpoints.pkl             LangGraph checkpoints: every chat, incl. paused confirmations
  store.json                  demo store: cart, orders, stock
  <user>/profile.json         semantic: {"budget_max": {"value": "40", "said": "2026-12-09"}, ...}
  <user>/episodes.json        episodic: one summary per session (asked, products seen/added, tools, outcome)
  <user>/chat_log.json        every exchange, marked consolidated once distilled (last 200 kept)
prompts/playbooks.json        procedural: how-tos per agent, several from Week 1 failures
skills/<name>/SKILL.md        procedural: one skill per folder (front matter: name, description, agents, triggers)
```

Writes are atomic (temp file + rename) and hold one lock per read-modify-write. Profile writes go through the memory
write guard, whether they come from the planner or from consolidation.

**Retrieval gate.** The planner's one LLM call also returns `"memory": true/false`. A message that refers to the past
("last time", "again"…) always opens it; with no answer, a plan with a discovery step opens it. Closed, the specialists
get no semantic or episodic memory (the trace says "skipped by the retrieval gate"); playbooks and skills are rules, so
they are always matched. The planner itself runs before the gate and sees the profile as before.

**Consolidation.** At the end of every finished turn the exchange is appended to `chat_log.json`. When
`CONSOLIDATE_EVERY` (default 6) exchanges are queued, a background task makes one small LLM call (the planner's model)
that returns `{"facts": {...}, "summary": "..."}`: the facts go through the write guard (checked against the shopper's
own words in the log), the summary is stored on each covered session's episode and used by recall. It has its own trace
(kind `consolidation`); `POST /api/memory/consolidate` runs it on demand. Evals set `CONSOLIDATE_EVERY=0`.

| Memory | Populated (write) | Used (read) | Trace row |
|---|---|---|---|
| Retrieval gate | planner, once per turn | decides whether semantic + episodic are read for the specialists | `Retrieval gate · retrieve` / `skip` |
| Semantic | planner, when the shopper states a lasting fact; consolidation (both after the write guard) | context builder, before each agent's first LLM call, if the gate is open → `<shopper_profile>` | `Semantic · saved …` / `Semantic · read N facts → agent` |
| Episodic | end of every finished turn (one summary per session); consolidation adds a `summary` | gate open and a session matches, or the message refers to the past → `<past_sessions>` | `Episodic · session summary saved` / `Episodic · recalled N` or `not needed` |
| Procedural | by hand (`prompts/playbooks.json`, `skills/*/SKILL.md`), loaded at startup | each specialist, ranked by agent + task → `<playbook>` | `Procedural · N playbooks → agent` |
| Session state | after every turn (LangGraph checkpoint) | when the same chat continues, also after a restart | `Session state · checkpoint saved` |
| Chat log | end of every finished turn | consolidation, every 6 exchanges | `Chat log · N/6 exchanges queued` |

Every memory span carries `memory`, `op` (read/write), `used`, `agent` and `file`; the trace page lights the matching memory boxes in its overview and graph and lists them in the Memory view.

## 6. Trace

Every turn is one trace: spans for the request, planner, each agent, LLM call (model, tokens, cost), tool call,
MCP request, UI card, and **harness** events (`kind: "harness"`, `harness: plan|context|memory|budget|tools|guardrail`,
`outcome`). The same trace goes to:

- `/trace` (live): **Overview** (architecture lit by the current turn only), **Graph** (one turn replayed step by step,
  harness interventions included), **Memory** (gate, three pillars, consolidation), **Tools**, and **Harness** (every
  part totalled across turns).
- the CLI (`scripts/ask.py`): one line per step with tokens, cost and ms; harness lines with ✓ ◆ ↻ ■ ✗ icons; a
  per-turn harness + budget line.
- `traces/<id>.json`, and LangSmith under the same run id.

## 7. Evals

```
cases.json / heldout.json → run.py (real agent, MCP server in-process, one process per run)
   → results/raw/<name>-rN.json (full records) → graders.py (code) + judge.py (LLM) → report.py → results/<name>.md
```

Each case gets a fresh store, shopper and memory folder (`evals/.memory/<run>`), and can set faults, budgets and context
windows. Grading reads only the saved records, so it can be repeated without the agent. Numbers: [EVALS.md](../EVALS.md).

**False-outage guard** (`agent.GatewayChat`, `harness.false_outage`, added in Week 3): if a specialist says a tool is
unavailable without having called any, the harness asks the model once more (`guardrail:retry` in the trace).
