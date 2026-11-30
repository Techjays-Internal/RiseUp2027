# Framework comparison

Week 1 asks for a framework chosen for stated reasons. This is the research behind the choice:
criteria first, then a desk review of eight candidates, then a hands-on trial of the top two on
the same task. The decision and its reasons are logged in [`DECISIONS.md`](../DECISIONS.md).

Versions are the latest on PyPI on 2026-12-03.

## 1. What this agent needs (criteria, written before any trial)

| # | Criterion | Why it matters here | Weight |
|---|---|---|---|
| C1 | **Works with an OpenAI-compatible endpoint whose tool calls are emulated** | Development runs on SubAPI, which emulates function calling through a JSON envelope. A framework that only works with native tool calling, or sends parameters SubAPI rejects, is out. | Gate |
| C2 | **Structured final output** | Every run must end in `status` / `answer` / `sql`, which the API and the evals depend on. | High |
| C3 | **Tool-argument validation with retry** | SubAPI doesn't validate arguments; the framework should, and feed errors back to the model. | High |
| C4 | **Loop control** | Step and token budgets, and a clean stop. | High |
| C5 | **State and memory** | Week 2: follow-up questions; ideally persisted in PostgreSQL, which we already run. | Medium |
| C6 | **Human-in-the-loop / interrupts** | Week 2 guardrails: pause for confirmation, stop on policy. | Medium |
| C7 | **Observability** | A per-run trace is required from Week 1; Langfuse in Week 2. | Medium |
| C8 | **Streaming steps** | The Week 2 Chainlit UI shows each step live. | Medium |
| C9 | **Model swap** | Week 3 swaps Haiku / Sonnet / an open-weight model; must be config, not code. | Medium |
| C10 | **Maturity and fit** | Open-source licence (enterprise clients prefer it), active releases, Python, team familiarity. | Medium |
| C11 | **Code it saves vs the hand-written loop** | The Tuesday loop shows exactly what was tedious: message bookkeeping, structured output, argument validation, state, tracing, termination. | Medium |

## 2. Desk review (eight candidates)

● strong · ◐ partial or needs work · ○ weak or missing. Based on documentation; the top two are
then checked by experiment in section 3.

| Framework (version, licence) | C2 output | C3 arg validation | C4 loop control | C5 state | C6 interrupts | C7 tracing | C8 streaming | Notes |
|---|---|---|---|---|---|---|---|---|
| **LangGraph** 1.2.25, MIT | ◐ via a final tool or extra node | ● Pydantic tool schemas; ToolNode returns errors to the model | ● recursion limit, explicit edges | ● checkpointers incl. PostgreSQL | ● `interrupt()` built in | ● LangChain callbacks; Langfuse handler | ● node/message streaming; Chainlit has a LangChain callback | Explicit state machine: every step is a visible node. Largest ecosystem. Brings LangChain abstractions with it. |
| **PydanticAI** 2.78.0, MIT | ● typed `output_type` | ● typed tools, automatic retry on validation error | ● `UsageLimits` (requests, tokens) | ◐ message history; you persist it | ◐ deferred / approval-required tools | ● OpenTelemetry; Langfuse accepts OTel | ● `run_stream` / `iter` over steps | Smallest code for a typed agent. Less explicit control flow than a graph. |
| **OpenAI Agents SDK** 0.26.2, MIT | ● `output_type` | ● function tools with Pydantic schemas | ● `max_turns` | ◐ sessions (SQLite, Redis, SQLAlchemy) | ◐ guardrails; approvals limited | ◐ tracing exports to OpenAI by default; needs a custom processor | ● | Designed around OpenAI's Responses API; Chat Completions supported as a secondary path. |
| **Google ADK** 2.15.1, Apache-2.0 | ● output schema | ● | ● | ● session services incl. databases | ● callbacks | ◐ Google Cloud first | ● | Gemini-first; other models through a LiteLLM wrapper. Heavier runtime (runner, sessions, dev UI). Named in the FAQ. |
| **smolagents** 1.26.0, Apache-2.0 | ◐ | ◐ | ● max steps | ○ | ○ | ◐ | ◐ | Built around agents that write and execute Python, which cuts against a read-only, sandboxed design. Last release May 2026. |
| **LlamaIndex agents** 0.14.26, MIT | ● | ● | ● | ◐ | ◐ | ● | ● | Strong for retrieval over documents; that isn't this problem. |
| **CrewAI** 1.15.48, MIT | ● | ● | ◐ | ◐ | ◐ | ◐ | ◐ | Multi-agent roles and crews. One agent with three tools doesn't need that. |
| **Mastra** | — | — | — | — | — | — | — | TypeScript. Excluded: the project is Python. |

**Shortlist:** LangGraph and PydanticAI clear every criterion on paper with the fewest gaps.
OpenAI Agents SDK is the reserve: strong, but Responses-first, with tracing that defaults to
OpenAI's servers. ADK is Gemini-first. The remaining four miss the problem's shape.

## 3. Hands-on trial (LangGraph vs PydanticAI)

Both rebuild the Tuesday loop with the same three tools (`get_schema`, `run_sql`,
`submit_answer` / structured output), the same system prompt, the same model (Claude Sonnet via
SubAPI), and run the same five seed cases through `evals/run.py`. Time-boxed to two hours each.

Code: [`sqlagent/lg_agent.py`](../sqlagent/lg_agent.py), [`sqlagent/pai_agent.py`](../sqlagent/pai_agent.py),
baseline [`sqlagent/raw_loop.py`](../sqlagent/raw_loop.py); shared prompt and tools in
[`sqlagent/common.py`](../sqlagent/common.py).

## 4. Results

### Same task, same model: no difference in quality

| | Hand-written loop | LangGraph | PydanticAI |
|---|---|---|---|
| Seed cases passed | 5 / 5 | 5 / 5 | 5 / 5 |
| Model calls per question | 1–3 | 1–3 | 1–3 |
| Tokens per question | 5.1k–22.0k | 2.6k–17.4k | 5.0k–13.3k |
| Latency per question | 6–15 s | 5–16 s | 4–13 s |
| Worked with SubAPI's emulated tool calls (C1) | yes | yes, first try | yes, first try |

Token and latency ranges overlap and vary run to run; on five easy questions the framework doesn't
change quality. The choice rests on the capabilities the next two weeks need.

### Differences that matter

| Probe | LangGraph | PydanticAI |
|---|---|---|
| **Code for the agent** (non-blank lines, excluding shared `common.py`) | 106 (raw loop: 102) | **79** |
| **Structured final output** (C2) | Hand-built: a `submit_answer` tool, a `finish` node and a router | **Native**: `output_type=ToolOutput(SubmitAnswer)` |
| **Malformed tool call** `{"query": …}` instead of `{"sql": …}` (C3) | Error returned to the model: *"sql: Field required. Please fix the error and try again."* | Validation errors returned (missing `sql` **and** unexpected `query`); model retried and recovered within a retry budget |
| **Memory persisted in PostgreSQL** (C5) | **Built in**: `langgraph-checkpoint-postgres` 3.2.1, conversation threads | Manual: serialise message history yourself |
| **Pause for confirmation** (C6) | **Built in**: `interrupt()` + resume from a checkpoint | Deferred / approval-required tools; resume handling is yours |
| **Harness diagram** (Week 2 README) | **Generated** from the graph (`draw_mermaid()`) | Not applicable; control flow lives inside the library |
| **Chainlit** (C8) | LangChain callback integration exists | Stream with `iter()` and render steps yourself |

## 5. Decision: LangGraph

PydanticAI is the better framework **for this week's agent as it stands**: less code and a native
typed answer. LangGraph is the better framework **for the agent this project is building towards**,
and that's what decides it:

1. **Week 2 is harness work, and LangGraph's strengths are harness features.** Memory for follow-up
   questions persisted in the PostgreSQL we already run, and pausing for confirmation, are both built
   in. In PydanticAI they're code I would write and test myself.
2. **Guards become visible nodes.** SQL validation, budgets and policy checks can each be a node with
   an explicit edge, so the harness is inspectable, testable per node, and drawn automatically for the
   README. In PydanticAI the loop lives inside the library.
3. **Fits the Chainlit UI** through the existing LangChain integration.
4. **The cost is real but small:** about 27 more lines than PydanticAI, and the structured answer is
   hand-built. The `submit_answer` tool already uses a Pydantic schema, so arguments are validated.

**Runner-up: PydanticAI.** I'd pick it for a single-shot typed agent with no long-running state.
**What I'd borrow from it:** strict validation that also rejects unexpected arguments, and a retry
budget for malformed tool calls. Both are worth adding to the LangGraph harness in Week 2.

### Generated graph

```mermaid
graph TD;
    __start__([start]) --> agent;
    agent -.-> tools;
    agent -.-> finish;
    agent -.-> agent;
    tools --> agent;
    finish --> __end__([end]);
```
