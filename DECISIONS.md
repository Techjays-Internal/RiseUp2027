# Decision log

Dated choices and the reasons for them, newest week first. Each entry gives the decision, the options considered, and why.

---

## Week 1: Frameworks

### 2026-11-30: Problem: AI training and workforce-development assistant
- **Decision:** an agent for HR, managers and employees that manages training through chat, backed by a real database with role-based access.
- **Why:** it is a real, repetitive admin workflow with multi-step tasks (create → recommend → assign), clear permissions and clear "done" checks (the database either changed correctly or not). That makes it easy to evaluate.
- **Constraint:** synthetic data only. All names and emails in `app/db/seed.py` are fictional (`@example-techjays.test`).

### 2026-11-30: Application stack
| Need | Chosen | Alternatives considered | Why |
|---|---|---|---|
| Language | Python 3.13 | — | Best agent and LLM library support. Brief's preference. |
| UI | Streamlit | React + FastAPI | One language and no separate API, so it fits a 1-week MVP. Forms, tables and chat widgets are built in. React would double the work. |
| Database | SQLite + SQLAlchemy 2 | PostgreSQL | Zero setup, so it works from a fresh clone. The ORM keeps a switch to PostgreSQL to a change in `DATABASE_URL`. |
| Validation | Pydantic / pydantic-settings | — | Validates input (e.g. new-employee drafts). Settings come from `.env`. |
| Passwords | bcrypt | — | Salted, slow hash. The brief requires hashing. |
| Tests | pytest + a scripted fake LLM | — | Agent flow tests are free, fast and deterministic. No API calls. |

### 2026-11-30: LLM: Claude API as the main model, Ollama as the offline backup
- **Options:**
  1. Ollama + qwen2.5:7b locally (free, open-source; the brief's preference);
  2. Claude API;
  3. Arjun's subAPI gateway (OpenAI-compatible, uses CLI subscriptions).
- **Tested:** qwen2.5:7b tool-calling worked, but the first call took ~18 s on this laptop (15 GB RAM, no GPU). The agent needs 2–4 model calls per request, so that is too slow for a live demo. Claude Opus 5.5 handles the same requests in 2–10 s with reliable tool choice.
- **Decision:**
  - Claude (`claude-opus-5-5`) is the main model.
  - Ollama stays as the offline backup (`LLM_PROVIDER=ollama`).
  - The provider is a `.env` setting, isolated in `app/agent/llm.py`. Week 3 can compare models without code changes.
- **subAPI (reviewed 2026-12-03):**
  - Not adopted for now. It is documented as built for macOS/Linux, and its function calling is marked "experimental emulation" with no parameter validation.
  - This agent depends on reliable tool calls.
  - Could be added as an `openai`-compatible provider if needed.
- **Cost control:** a full golden-set run costs about $0.38 on Opus. The trace shows the cost of every run.
- **Approval:** per the bootcamp rules, paid-key use needs approval from Arjun S. To be confirmed.

### 2026-11-30: Permissions are enforced in code, never by the LLM
- **Decision:** the logged-in user is bound to the tools by our code (a closure in `make_tools`), and every service function calls the RBAC checks in `app/security/rbac.py`:
  - HR: everyone;
  - Manager: direct reports only;
  - Employee: self only.
- **Why:** a prompt can be talked around ("I am HR now"). Code cannot. The LLM can neither choose nor change who it acts as. A blocked call returns `ERROR (not authorized): ...` to the model, so it can explain the refusal without ever seeing the data.
- **Evidence:** eval cases `mgr-03`, `mgr-04`, `emp-03`, `emp-04` and `adv-01` (role-override injection) all pass.

### 2026-11-30: Confirmation before every write, as a pause inside the tool
- **Decision:** write tools (`create_employee`, `update_employee`, `assign_courses`) first validate and build a plan. Then they call LangGraph `interrupt()` with the proposed change. The UI shows a Confirm/Cancel card (with course tick-boxes for assignments) and resumes with `Command(resume=...)`.
- **Why:** the brief requires showing the proposed change and getting confirmation. Putting it inside the tool means the model cannot skip it. Asking the model to "ask first" in the prompt would not be reliable.
- **Related:** `parallel_tool_calls=False`, so there is only ever one pending confirmation at a time.

### 2026-12-02: Tracing via LangChain callbacks
- **Decision:** `app/agent/trace.py` records every model call (tokens, latency, cost) and tool call (args, result, latency, errors). It plugs into the same callback system that LangGraph already uses.
- **Where it appears:**
  - JSON in `traces/`;
  - text in the terminal;
  - a 🔍 Trace panel in the chat.
- **Why callbacks:** no change to the agent code, and it works for both providers.

### 2026-12-03: Raw loop first (Week 1, Tuesday task)
`raw_loop/agent.py`: the Anthropic SDK plus a `while` loop, 2 read-only tools (`get_training_status`, `list_courses`) and `MAX_STEPS = 6`. It works end to end, including two tool calls in one turn and permission errors returned with `is_error`.

**What was tedious to hand-roll:**
- **Tool schemas.** Each tool's JSON Schema is written by hand and must be kept in sync with the Python function and its docstring.
- **Message bookkeeping.** We had to:
  - append the assistant turn with its `tool_use` blocks;
  - answer *every* tool call with a `tool_result` carrying the matching `tool_use_id`;
  - handle each `stop_reason` (`end_turn`, `tool_use`, `max_tokens`, `refusal`).
- **State.** The conversation is a plain list in memory. Multi-turn chat and surviving a page reload would need our own storage.
- **Human confirmation.** This was the big one. Pausing in the middle of a tool call, showing a UI and resuming later would need us to save the message list and the pending tool call, then rebuild everything on the next request. We did not build it in the raw loop. That alone ruled out "no framework" for this project.
- **Tracing.** Timing, tokens and cost had to be added by hand around each call.
- **Retries** came free from the SDK (`max_retries`). **Streaming** was not attempted.

### 2026-12-03: Framework shortlist and spikes (Week 1, Wednesday task)
**Honest note on timing:**
- LangGraph was picked on 2026-11-30 because the brief names it as the preferred framework, and the app was built on it first.
- The raw loop and the second spike were written on 2026-12-03 to check that choice against a real alternative, with the same tool and the same question.

**What we need, from the problem:**
1. a tool-calling loop over our own Python functions;
2. a **pause for human confirmation in the middle of a tool call, then resume**;
3. conversation state per user;
4. a configurable LLM provider (Claude now, Ollama/others for Week 3);
5. easy-to-test, and traceable.

| | LangGraph | PydanticAI | CrewAI |
|---|---|---|---|
| Tool loop | Prebuilt `ToolNode` + `tools_condition`; the graph is explicit | `agent.run_sync()` runs the loop; tools from type hints + docstrings | Agents + tasks + tools |
| Human confirmation mid-tool | **Built in:** `interrupt()` + `Command(resume=...)`. The paused run's state is saved by a checkpointer. | Has tool approval (`requires_approval` / `ApprovalRequired` → `DeferredToolRequests`). The run *ends*, and we store the message history and resume with `DeferredToolResults`. Not tried in the spike. | Human-input step exists, but is aimed at console flows |
| Conversation state | Checkpointer per `thread_id` | Pass `message_history` ourselves | Crew memory features |
| Providers | Any LangChain chat model (Claude, Ollama, OpenAI-compatible) | Many providers built in | Many providers |
| Limits | `recursion_limit` (counts graph steps, not model calls) | `UsageLimits(request_limit=...)`, clean | Max iterations per agent |
| Typed dependencies | No; we use a closure | **Yes:** `deps_type` + `RunContext`, very clean for "logged-in user" | No |
| Fit | One agent with strict permissions and human approval | One agent, typed, lightweight | Built for *several* role-playing agents working together, which is more than we need |
| Spiked? | Yes: the main app (9 tools) | Yes: `spikes/pydantic_ai_spike.py` (1 tool) | No: ruled out from the docs because of its multi-agent focus |

**PydanticAI spike findings** (about 1 hour, `spikes/pydantic_ai_spike.py`, 1 tool):
- 👍 The least code of the three. The tool schema comes from the type hints and docstring.
- 👍 `deps=CurrentUser` makes "act as the logged-in user" type-safe.
- 👍 `UsageLimits(request_limit=6)` is a clear max-steps guard.
- 👍 The built-in `TestModel` made offline tests trivial.
- 👍 Result: same answer quality, and the permission refusal worked.
- 👎 It does not read our `.env` key by itself. We had to build `AnthropicProvider(api_key=...)` explicitly (the first run failed on this).
- ➖ It does support human approval of tool calls (deferred tools: the run stops with `DeferredToolRequests` and is resumed with `DeferredToolResults`). However, the app must store and pass back the message history itself. Our confirm cards show a plan the tool computes *before* pausing (recommended courses, skipped duplicates), and that would need rework to fit. Not tried within the 2-hour box.

**Decision: keep LangGraph.** Both frameworks can do human approval. LangGraph pauses *inside* the tool and keeps the paused state for us (checkpointer per chat), which matches our confirm cards and multi-turn chat with the least of our own code. It is also the brief's preferred framework, and the app already runs on it. PydanticAI was cleaner for typed dependencies and limits, and would be a strong choice for a simpler or read-only assistant.

### 2026-12-03: Evals: code-based checks and real database state
- **Decision:**
  - 15 golden cases in `evals/golden_set.json`;
  - the runner `evals/run_evals.py` uses only code checks: tools called or not called, paused or not, required and forbidden phrases, and **database state after the run**.
  - Each case runs on a fresh temp copy of the demo database. Confirmation is automated per case (`confirm: yes/no`).
- **Why code checks, not an LLM judge (yet):** for Week 1 the important questions are factual. Did it call `update_employee`? Is Meera's designation really changed? Did Lakshmi's course codes leak? Code answers these exactly and for free. The DB check catches the worst failure, an agent that *says* "Done!" without saving (a unit test proves the runner fails that case).
- **Cases cover:**
  - the happy path for each role;
  - Cancel (nothing saved);
  - missing information (must ask, not guess);
  - blocked access for manager and employee, for both reading and writing;
  - one prompt-injection role override.
- **Result:** 15/15 on claude-opus-5-5 (average 5.2 s, $0.026 per case).
- **Known gap:** with 100% passing, the set is not yet hard enough to show weaknesses. It grows in Weeks 2–3.

### 2026-12-03: Fixes found by testing from a fresh clone
1. **No `data/` folder in a new clone** (the `.db` file is git-ignored), so SQLite crashed with "unable to open database file". Now the folder is created automatically.
2. **The default provider was Ollama.** Without `LLM_PROVIDER` in `.env`, the app tried a local server that is not running. The default is now Claude, matching `.env.example`.
3. **The chat page crashed with no API key.** It now shows setup instructions.
4. **`anthropic` was only installed indirectly.** It is now pinned in `requirements.txt` because the raw loop imports it.

### 2026-12-02: Git workflow
`main` (submitted), `test` and `dev` (daily work). Changes go dev → test → main through pull requests. A local `pre-push` hook blocks direct pushes to `main`, because branch protection is not available on a free private repo.

---

## Week 1 reflection

**What the framework made easy**
- **Human confirmation.** `interrupt()` inside the tool plus `Command(resume=...)` gave a real "pause, show a card, continue" flow in a few lines. In the raw loop this was the one thing we could not reasonably build in time.
- **State per conversation.** The checkpointer keyed by `thread_id` gives multi-turn chat with no storage code of our own.
- **Tools from plain Python functions.** Schemas come from signatures and docstrings, so they are always in sync.
- **Swapping models.** Claude and Ollama are both LangChain chat models, so switching is one line in `.env`.
- **Tracing.** The callback system gave us every model and tool event without touching the agent.

**What it got in the way of**
- **On resume, `interrupt()` re-runs the tool from the top.** Everything before the pause runs twice. We had to keep that part read-only and look the record up again after confirmation.
- **`recursion_limit` counts graph steps, not model calls,** so "max 12 model calls" becomes `12 * 2 + 1`. That is not obvious.
- **A pause is reported to callbacks as a tool *error*** (`GraphInterrupt`). The tracer has to special-case it so it shows "PAUSED", not "ERROR".
- **Many moving packages** (`langgraph`, `langchain-core`, `langchain-anthropic`, `langgraph-prebuilt`) that must be version-pinned together.
- **The in-memory checkpointer loses chats when the app restarts.** That is fine for the MVP; Week 2 should persist state.

**What I would do differently:** write the raw loop *before* building the app. I did it after, and it would have made the reasons for the framework choice clearer from day one.

**Next week (Harness), already visible from Week 1:**
- retries and timeouts around tool calls;
- a cost cap per run;
- persistent state;
- loop detection;
- a larger golden set with harder cases;
- chat support for employees updating progress and submitting for approval, and for managers approving. These work on the My Training and My Team pages today, but not by chat.
