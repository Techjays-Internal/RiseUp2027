# Decision log

Dated choices and the reasons for them. Newest at the bottom.

## 2026-12-04: Problem is a personal finance agent

- **Options considered.** Daily planner, meal and calorie tracker, habit tracker, personal finance agent.
- **Choice.** Personal finance agent.
- **Why.** It is used several times a day, and money is exact: "food in November = Rs 1,070" is right or wrong, which makes evals simple. A day plan or a calorie estimate has no single correct answer. A habit tracker barely needs a model at all.

## 2026-12-04: Model access through SubAPI, configured by environment variables

- **Choice.** The agent speaks OpenAI Chat Completions to whatever `OPENAI_BASE_URL` points at. The default is a local SubAPI gateway backed by a signed-in Claude Code.
- **Why.** No metered API key is needed during the bootcamp, and swapping the model later (week 3) is a change to `.env`, not to code.
- **Consequences taken on board.**
  - SubAPI rejects `temperature`, `max_tokens` and similar fields, so none are sent.
  - It does not enforce tool parameter schemas, so `tools.py` checks every argument itself.
  - It resends the whole conversation on every call, so chat history is cut to the last 6 messages.
  - Retries are off. A retry loop only burns subscription allowance.

## 2026-12-04: Bank SMS parsing is regex, not the model

- **Options.** Let the model read the alert, or parse it with patterns and let the model only choose a category.
- **Choice.** Patterns (`sms.py`), exposed to the agent as the `parse_bank_sms` tool.
- **Why.** The amount in a bank alert is a fact. Pattern matching gives the same answer every time, costs nothing, and can be unit tested without a model. It also means that if this is ever fed real alerts from a phone, the raw message need not be the thing the model reasons about.
- **Trade-off.** New alert formats need a new pattern. The model would cope with them unaided.

## 2026-12-04: Amounts stored as whole paise

- **Why.** Floating point sums drift (ten payments of 0.10 do not add up to exactly 1.00). Integers do not. There is a unit test for this.

## 2026-12-04: Two guardrails live in code, not in the prompt

- **Choice.** `add_transaction` refuses an amount that is not in the user's text or a parsed alert. `parse_bank_sms` refuses OTP and verification messages.
- **Why.** A prompt rule is a request; a check in the tool is a guarantee. The worst failure for this product is a transaction the user never made.
- **Trade-off.** An amount written in words ("two hundred") is refused, and the agent has to ask the user to confirm it as a number.

## 2026-12-04: What was tedious in the hand-written loop

`raw_agent.py` is the loop with no framework: about 60 lines for the loop itself, but the parts around it added up.

- **Tool schemas are written twice.** Once as JSON schema for the model, and again as hand-written checks in each function. The two can drift apart.
- **Argument handling.** Tool arguments arrive as a JSON string. Decoding it, rejecting unknown or missing keys and turning every failure into a message the model can act on took more code than the loop.
- **Message bookkeeping.** After a tool call the assistant message must be appended exactly as received, followed by one `tool` message per `tool_call_id`. Getting this wrong fails silently: the model simply never sees the result.
- **Tracing.** Timing, token counts and step numbering had to be threaded through the loop by hand.
- **Errors.** HTTP errors, timeouts, non-JSON bodies and empty responses each needed their own branch in `llm.py`.
- **Not done at all.** Streaming, retries with backoff, and parallel tool execution.

## 2026-12-04: Framework is PydanticAI

**Shortlist, judged against what this agent needs:** typed tool arguments, a shared database handle passed to tools, a step limit, per-step tokens and latency, and an OpenAI-compatible endpoint that is not OpenAI.

| Framework | For | Against |
|-----------|-----|---------|
| OpenAI Agents SDK | Small API; run hooks for tracing; speaks Chat Completions | Its tracing uploads to OpenAI unless switched off |
| PydanticAI | Tool schemas and validation from type hints; dependencies injected into tools; usage limits; scripted test models built in | Younger API that changes often; sends `strict: true` on tools by default |
| LangGraph | Explicit graph, checkpoints, human-in-the-loop | Built for branching multi-step workflows. This agent is one loop with three tools, so the graph would be ceremony |

LangGraph was dropped on fit without a spike. The other two were spiked.

**Spikes** (`spikes/`, the same prompt and one `add_transaction` tool, through SubAPI):

| | OpenAI Agents SDK 0.26.2 | PydanticAI 2.78.0 |
|---|---|---|
| Worked first time | Yes, with tracing disabled | No. HTTP 400: SubAPI rejects `function.strict` |
| Fix | None needed. Strict mode off works; on gives the same 400 | `Tool(..., strict=False)` |
| Time for one tool call and an answer | 7.3 s | 7.8 s |
| Input tokens | 4,177 | 4,122 |

Cost and speed are the same, so the choice rests on fit.

**Choice: PydanticAI.**

- Tool arguments are declared once, as type hints. That removes the "schema written twice" problem from the raw loop.
- `RunContext` passes the database connection and the trace into every tool without globals.
- `UsageLimits(request_limit=...)` is the step limit.
- `FunctionModel` lets the agent be tested with a scripted model, which the week 3 evals will need.

**Trade-offs accepted.**

- The API moves quickly. The spike already hit one deprecation warning.
- The OpenAI Agents SDK needed less configuration to work with SubAPI.
- It is less widely used than LangGraph or the OpenAI Agents SDK, so there is less shared experience to draw on.

## 2026-12-04: The hand-written loop stays as a second implementation

- **Choice.** Keep `raw_agent.py` selectable with `--agent raw`, and fall back to it when PydanticAI cannot be imported.
- **Why.** Both agents share the tools, prompt and trace, so the golden set can compare them. The fallback also covers a real problem seen today: on this Windows machine an Application Control policy blocked a native library (`jiter`, pulled in by the `openai` package) on the first import after install. It loaded on every later attempt, but the raw loop has no native dependencies and always runs.

## 2026-12-04: Reflection after rebuilding on the framework

**What the framework made easy.**

- Tool schemas, argument decoding, the message bookkeeping and the step limit are no longer my code. The framework file is not shorter overall, because the typed tool wrappers and their docstrings take the space the JSON schemas used to.
- Testing with a scripted model took three short tests.

**What it got in the way of.**

- **Strict tools.** The default `strict: true` is right for OpenAI and wrong for SubAPI. The error was clear, but it is a default that had to be found.
- **Threads.** PydanticAI runs synchronous tools on a worker thread. SQLite refused the connection from another thread, and the first real run failed to save. The fix was `check_same_thread=False` plus `sequential=True` on the tools. The agent behaved correctly during the failure: it reported that nothing was saved.
- **Per-step latency.** There is no simple "model call finished" callback, so the run is stepped node by node with `agent.iter` to time each model call for the trace.
- **Validation is now in two places.** PydanticAI checks types and enums; `tools.py` still checks dates, limits and the amount guardrail. This is deliberate, so both agents behave the same, but it is duplication.

**Result.** Both agents pass 15 of 15 golden cases at the same speed (about 9 s per case). On this problem the framework buys cleaner code, not better answers. The golden set is too easy to separate them; making it harder is week 2 and week 3 work.
