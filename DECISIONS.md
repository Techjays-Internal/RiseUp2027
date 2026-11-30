# Decision log

Dated choices and the reasons for them. Newest at the bottom.

---

### 2026-12-04: Problem: hotel guest complaint desk (brief #4, Customer Complaint Resolution)
- **Chosen:** a single fictional 120-room business hotel (Lakeview Hotel, Chennai), with a central guest relations executive as the user.
- **Why a hotel and not a generic store:** urgency depends on facts the agent has to look up (is the guest in the room right now? Is this the third time?). That gives a real reason for an agent, and gives answers that tests can check exactly.
- **Kept small on purpose:** 10 common issues plus `safety_incident` and `other`, 6 departments, 3 severity levels, 4 seed tickets. The process is modelled on common hotel SOP templates: log, department fix, service recovery, Duty Manager escalation, follow-up.

### 2026-12-04: Repeat calls are first-class
A guest calling again about an unfixed problem is a service failure, not a new complaint. Five ticket types: `new`, `follow_up` (open, not yet due), `overdue` (open, past due), `reopened` (fixed, came back), `repeat` (3rd report this stay). Every type except `follow_up` raises severity one level and goes to the Duty Manager.

### 2026-12-04: The LLM decides; code checks the decision before anything is written
- **Options:** (a) let the LLM decide everything; (b) compute everything in code and use the LLM only for wording; (c) the LLM decides, then `log_ticket` checks the decision against `policy.py` and returns `REJECTED: <field> should be X because Y` so the model can correct it.
- **Chosen: (c).** The hotel's rules (severity, escalation) must never be broken in the log, but picking the issue, spotting a safety risk or a request for a manager, and reading the ticket history are real judgement calls for the model.
- **Trade-off:** the final ticket's severity and escalation are always policy-correct once logged, so the evals also report the **first-try policy rate** (no REJECTED round-trip). That number is where the model's own reasoning shows up.

### 2026-12-04: Model access through subAPI (local OpenAI-compatible gateway)
- **Why:** develop and run evals on the Claude Code subscription with no metered API key. The app only knows `OPENAI_BASE_URL` / `OPENAI_API_KEY` / `OPENAI_MODEL` from `.env`, so a real provider is a config change.
- **Constraints accepted:** tool calling is *emulated* (the gateway puts schemas in the prompt and does not validate arguments), so we validate every tool argument with Pydantic. No parallel tool calls (`parallel_tool_calls=False`). Tools cannot be combined with `response_format`, so the final result is a `log_ticket` tool call, not structured output. Each request starts a CLI process, so expect about 4–6 s per model call. Gateway needs `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`.
- **Cost:** subscription usage has no per-call price; traces record tokens so a cost estimate can be added (Week 2).

### 2026-12-04: Raw loop first (`raw_loop.py`)
What was tedious to write by hand:
- **Tool schemas:** writing the JSON schema for each tool and keeping it in sync with the Python function.
- **Message bookkeeping:** appending the assistant turn with its `tool_calls`, then one `tool` message per `tool_call_id`, in the right order, every step.
- **Errors:** catching bad JSON, unknown tools and validation errors, and turning them into a message the model can act on.
- **Tracing:** timing and token counts are manual `perf_counter` and `print` calls scattered through the loop.
- **Step limit and state:** a manual `for` loop; nothing persists between steps except the message list.

### 2026-12-04: Framework: LangGraph
| Option | Fit for this problem | Concern |
|---|---|---|
| **LangGraph** | Explicit graph (agent ⇄ tools), `ToolNode` runs tools and returns argument-validation errors to the model, `recursion_limit` gives a step cap, callbacks give a full trace, and it grows into branching/human-approval nodes in Week 2 | More concepts (state, nodes, edges); LangChain message types |
| Pydantic AI | Typed tools and outputs, very little code | Graph/branching control is less explicit; less familiar to the team |
| OpenAI Agents SDK | Simple agent + tools + tracing | Defaults to the Responses API, which subAPI does not implement; needs the Chat Completions model adapter |

**Chosen: LangGraph.** It is a small, visible loop, the tool error handling and step cap come built in, and the callback system gives the per-step trace the bootcamp requires without hand-written timing code.
> **TODO (you):** add your spike notes: time spent on each of the top 2 and what broke.

### 2026-12-04: Evals v1
18 cases in `evals/cases.json`: one per common issue (10), four repeat-call cases (follow-up, overdue, reopened, 3rd report), safety, `other`, a request for a manager, and an unknown guest. Checks are exact-match on ticket fields plus one trajectory check (`get_guest` must be called first). `tests/test_policy.py` re-derives every expected answer from the written rules, so a typo in the golden set fails the unit tests.

### Reflection (Week 1, fill in on Friday)
> **TODO (you):** what LangGraph made easy, what it got in the way of, and the worst failures from your eval run.
