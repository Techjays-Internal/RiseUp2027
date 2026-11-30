# Framework spikes: PydanticAI vs LangGraph

Throwaway experiments for week 1, Wednesday: rebuild the raw loop
(`incident_agent/loop.py`) on two frameworks and compare. The decision and the
numbers are in `DECISIONS.md` ("Framework shortlist and two spikes").

```sh
python3 -m venv spikes/.venv-pydanticai && spikes/.venv-pydanticai/bin/pip install "pydantic-ai-slim[openai]==2.78.0" python-dotenv
python3 -m venv spikes/.venv-langgraph  && spikes/.venv-langgraph/bin/pip install langgraph==1.2.25 langchain-openai==1.8.5 python-dotenv

spikes/.venv-pydanticai/bin/python spikes/pydanticai/spike.py fixtures/incidents/worker-hang   # one incident
spikes/.venv-langgraph/bin/python  spikes/langgraph/spike.py  fixtures/incidents/worker-hang
spikes/.venv-pydanticai/bin/python spikes/run_all.py pydanticai                              # all 5, graded
spikes/.venv-langgraph/bin/python  spikes/run_all.py langgraph
```

Both spikes reuse the same tool functions (`incident_agent/tools.py`), the
same system prompt and the same grader, so only the framework differs.

---

## The one idea: automatic vs manual

Every agent runs the same loop:

```
ask the model ──> did it ask for tools? ──yes──> run them, add the results ──> ask the model again
                        │
                        no ──> that reply is the report. Done.
```

- **Raw loop (Tuesday):** you wrote every step: the JSON schemas, the
  `while True`, parsing arguments, the message format, the step counter.
- **PydanticAI = automatic gearbox.** You hand it a model, a prompt and some
  Python functions. It runs the loop. You change its behaviour through settings
  and hooks.
- **LangGraph = manual gearbox.** It runs a flowchart, but *you* draw the
  flowchart: the boxes (nodes), the arrows (edges) and the rules for which
  arrow to take.

| Job | Raw loop (`loop.py`) | PydanticAI | LangGraph |
|---|---|---|---|
| Tool schema (JSON) | written by hand in `TOOL_SCHEMAS` | read from the function signature + docstring | read from the function signature + docstring (`@tool`) |
| Check the model's arguments | by hand (`run_tool`, `TypeError`) | automatic (pydantic), bad args go back to the model | automatic (pydantic) inside `ToolNode` |
| The loop itself | `while True:` | inside `agent.run()` | the graph you draw |
| Message format (tool_call_id etc.) | by hand | automatic | automatic (`add_messages`, `ToolNode`) |
| Step cap | `model_calls >= max_steps` | `UsageLimits(request_limit=15)` | your own counter in the state + an arrow |
| Forced final report | extra call with `tool_choice='none'` | catch `UsageLimitExceeded`, run again with tools off | a `finalise` node |
| Trace | timing code around each call | a "capability" with hooks around every call | timing code inside your nodes and tools |
| Gemini thought signature | `_echo_tool_call` (bug fix) | handled by `OpenAIChatModel` | not handled by `ChatOpenAI`; Gemini needs `langchain-google-genai` |

---

## PydanticAI, line by line (`pydanticai/spike.py`)

### 1. Tools are plain functions (lines 67-96)

```python
def query_logs(ctx: RunContext[Incident], contains: Optional[str] = None, ...,
               kind: Optional[Literal['app', 'request']] = None, limit: int = 20) -> dict:
    """Search the production service logs ...

    Args:
        contains: Case-insensitive text to match ...
        kind: 'app' for log lines, 'request' for HTTP requests.
    """
    try:
        return raw_tools.query_logs(ctx.deps, contains=contains, ..., limit=limit)
    except raw_tools.ToolError as exc:
        raise ModelRetry(str(exc)) from exc
```

What PydanticAI does with this, without being asked:

1. **Builds the schema** the model sees. `kind: Literal['app', 'request']`
   becomes `{"enum": ["app", "request"]}`; `limit: int = 20` becomes an integer
   with default 20. The `Args:` lines become each parameter's description.
2. **Validates the model's call.** If the model sends `{"limit": "lots"}`,
   your function never runs. PydanticAI sends the model this tool result
   (checked offline with a fake model):
   `{"error":[{"loc":["limit"],"msg":"Input should be a valid integer, unable to parse string as an integer","input":"lots"}]}`,
   and the model tries again with a fixed call.
3. **`ctx` is not shown to the model.** The first parameter `ctx: RunContext`
   is how the framework hands the tool extra things. Here `ctx.deps` is the
   `Incident` we passed to `agent.run(..., deps=incident)`, so the tool knows
   which fixture to read. ("deps" = dependencies: things your tools need that
   the model shouldn't control.)
4. **`ModelRetry`** means "tell the model what went wrong and let it retry".
   Example: the model asks for `min_severity='LOUD'`; our tool raises
   `ToolError('min_severity must be one of ...')`; we turn it into `ModelRetry`;
   the model sees the message and fixes its call. `retries=2` on the Agent
   caps how many times per tool.

### 2. The model (lines 102-104)

```python
client = AsyncOpenAI(base_url=config.base_url, api_key=config.api_key, max_retries=config.max_retries)
model = OpenAIChatModel(config.model, provider=OpenAIProvider(openai_client=client))
```

`OpenAIChatModel` speaks the Chat Completions API, which both SubAPI and
Gemini's OpenAI endpoint understand. We pass our own client so SubAPI keeps
`max_retries=0` (SubAPI asks clients not to retry).

### 3. The agent (lines 107-108)

```python
agent = Agent(model, deps_type=Incident, instructions=PROMPT.format(...),
              tools=[query_logs, get_service_status], capabilities=[tracer], retries=2)
```

That's the whole configuration: which model, what prompt, which tools,
which add-ons (`capabilities`).

### 4. Running it (lines 111-120): the whole loop is one line

```python
with capture_run_messages() as messages:
    try:
        result = await agent.run(incident.report, deps=incident,
                                 usage_limits=UsageLimits(request_limit=max_steps))
        report = result.output
    except UsageLimitExceeded:
        result = await agent.run(FINALISE_PROMPT, deps=incident, message_history=messages,
                                 model_settings={'tool_choice': 'none'})
```

What happens inside `agent.run(...)` on `worker-hang`:

```
1. sends: instructions + "A candidate finished all three rounds..." + tool schemas
2. model replies: call query_logs(contains='save-assessment', start='2026-11-25T10:30:00Z', ...)
3. PydanticAI validates the arguments, calls query_logs(...), gets 6 entries
4. sends the conversation again, now with the tool result
5. ... repeats ...
8. model replies with text and no tool call  ->  run() returns, result.output = the report
```

- `UsageLimits(request_limit=15)`: before each model call PydanticAI checks
  the count. The 16th would raise `UsageLimitExceeded`.
- `capture_run_messages()` keeps the conversation, so when the limit is hit we
  can start a second run with `message_history=messages` (the same
  conversation) and `tool_choice='none'` (the model must answer in text). This
  is the raw loop's "forced final report".
- `await` / `async`: PydanticAI is built on asyncio. `asyncio.run(...)` in
  `main()` runs it. (There is also `agent.run_sync(...)` if you prefer.)

### 5. The trace (lines 34-64): hooks around every call

```python
class Tracer(AbstractCapability):
    async def wrap_model_request(self, ctx, *, request_context, handler):
        t0 = time.monotonic()
        response = await handler(request_context)   # <- the real model call happens here
        self.steps.append({'kind': 'model', 'latency_ms': ..., 'input_tokens': response.usage.input_tokens, ...})
        return response
```

A "capability" is an add-on with hooks. `wrap_model_request` wraps every
model call: code before `handler(...)` runs before the call, code after runs
after it. It works like a stopwatch: start it, let the call happen, stop it,
write it down. `wrap_tool_execute` does the same for every tool call.

The same hooks are where week-2 work would go:

| Week 2 item | PydanticAI hook / setting |
|---|---|
| shorten old tool results | `ProcessHistory` capability (edit the messages before each call) |
| tool timeouts | `tool_timeout=` on the Agent |
| cost cap | `UsageLimits(total_tokens_limit=...)` |
| loop detection | a hook in `wrap_tool_execute` that remembers previous (name, args) |
| confirm before a write | raise `ApprovalRequired` in the tool; the run pauses with a list of calls to approve |

---

## LangGraph, line by line (`langgraph/spike.py`)

### 1. State: what travels through the graph (lines 36-38)

```python
class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    model_calls: int
```

Every node receives the current state and returns **only what changes**.
`add_messages` is a "reducer": it tells LangGraph that when a node returns
`{'messages': [new_reply]}`, the new message is **appended**, not swapped in.
`model_calls` has no reducer, so a returned value replaces the old one.

Example: state has 3 messages; the `agent` node returns
`{'messages': [reply], 'model_calls': 1}`. The new state is 4 messages and
`model_calls = 1`.

### 2. Tools (lines 42-88)

```python
@tool(parse_docstring=True)
def query_logs(contains: Optional[str] = None, ..., limit: int = 20) -> str:
    """Search the production service logs ...
    Args: ...
    """
    try:
        return json.dumps(raw_tools.query_logs(incident, **args))
    except raw_tools.ToolError as exc:
        raise ToolException(str(exc))
```

Like PydanticAI, `@tool` builds the schema from the signature and docstring.
Differences:
- No `ctx`: the tool reaches `incident` through the enclosing function
  (`build(incident, ...)`), a Python closure. (LangGraph also has
  `InjectedState`/`ToolRuntime` for this.)
- `ToolException` + `ToolNode(handle_tool_errors=True)` sends the error text
  back to the model as the tool's result, the same idea as `ModelRetry`.
- The trace timing is written inside each tool, because we run our own nodes.

`llm.bind_tools(tools)` attaches the tool schemas to the model, so every call
through `llm_with_tools` sends them.

### 3. Nodes: the boxes of the flowchart (lines 100-109)

```python
def agent(state):        # ask the model
    return {'messages': [call_model(llm_with_tools, state['messages'])],
            'model_calls': state['model_calls'] + 1}

ToolNode(tools)          # prebuilt box: runs every tool call in the last message,
                         # adds one ToolMessage per call (with the right tool_call_id)

def finalise(state):     # step cap hit: ask for the report with tools turned off
    prompt = HumanMessage(FINALISE_PROMPT)
    reply = call_model(llm.bind_tools(tools, tool_choice='none'), state['messages'] + [prompt])
    return {'messages': [prompt, reply]}
```

### 4. Edges: the arrows, and the rules for choosing one (lines 111-124)

```python
def after_agent(state):  return 'tools' if state['messages'][-1].tool_calls else END
def after_tools(state):  return 'agent' if state['model_calls'] < max_steps else 'finalise'

graph.add_edge(START, 'agent')
graph.add_conditional_edges('agent', after_agent, ['tools', END])
graph.add_conditional_edges('tools', after_tools, ['agent', 'finalise'])
graph.add_edge('finalise', END)
app = graph.compile()
```

As a picture:

```
START ──> [agent] ──asked for tools──> [tools] ──under the cap──> back to [agent]
             │                            │
             └──no tool calls──> END      └──cap reached──> [finalise] ──> END
```

`compile()` checks the graph (every arrow points at a real box) and returns
an app you can run.

### 5. Running it (lines 138-140)

```python
final = app.invoke({'messages': [SystemMessage(prompt), HumanMessage(report)], 'model_calls': 0},
                   {'recursion_limit': 2 * max_steps + 5})
```

LangGraph moves the state from box to box along the arrows until it reaches
`END`, then returns the final state. On `worker-hang`:

```
agent    -> model asks for 2 query_logs calls          (model_calls = 1)
tools    -> runs both, appends 2 ToolMessages          (after_tools: 1 < 15 -> agent)
agent    -> model asks for 2 more                      (model_calls = 2)
...
agent    -> model answers with text, no tool calls     (after_agent -> END)
```

`recursion_limit` is LangGraph's own safety net. It counts **boxes visited**,
not model calls (one round = 2 boxes), which is why the step cap is our own
`model_calls` counter.

### 6. The bug you can only make in the manual version

The first version checked the cap in `after_agent`:
`'tools' if model_calls < max_steps else 'finalise'`. On the last step, the
model's reply *asked for tools*, and the graph jumped to `finalise` without
running them. The conversation then held a tool call with no tool result,
which OpenAI-style APIs reject. LangGraph ran exactly what was drawn. The
fix was to check the cap after `tools`. PydanticAI never lets this happen,
because it owns the loop.

That's the trade-off in one example: **manual gives you control of every
arrow, and makes you responsible for every arrow.**

### Where LangGraph shines

- You can **see** the agent: `app.get_graph().draw_mermaid()` prints the
  flowchart.
- **Pause and resume:** `interrupt()` inside a node stops the run and saves
  the state (with a checkpointer). A human approves, and the run continues,
  even hours later. That's ideal for agents that change things, with multiple
  stages.
- Multi-agent and branching workflows (planner -> investigator -> reviewer)
  are just more boxes and arrows.
