# Web Chat App Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local FastAPI chat app where a synthetic customer chats with the LangGraph support agent, an admin approves or denies gated actions from a live queue, and every agent message links to its trace.

**Architecture:** Each customer message is one agent turn on the session's LangGraph thread (persistent `SqliteSaver`), run in a worker thread by `ChatService`, against one persistent store DB. App state (sessions, messages, approvals) lives in a separate SQLite file. Pages are static HTML + vanilla JS that call a JSON API; the chat page gets new messages over an SSE stream that polls the app DB server-side, so worker threads never touch the event loop. Approve/Deny resumes the paused thread in a background task with the chat-mode prompt.

**Tech Stack:** FastAPI, uvicorn, plain HTML/CSS/JS (no build step, no template engine), SQLite, LangGraph `SqliteSaver`, pytest with FastAPI `TestClient` (httpx) and the existing `tests/fakes_lc.py:ScriptedChatModel`.

**Spec:** `docs/superpowers/specs/2026-12-07-week2-harness-and-chat-design.md`, section 5.4 (also 5.3 for pause/resume, 6 for the firm rule).

## Global Constraints

- Harness items ship first; this app must not change CLI or eval behaviour. `uv run pytest` and `uv run run-evals` results must be unchanged after every task.
- Never move a safety rule into the prompt: approval tiers, scoping and remedy blocks stay in the tools. The chat prompt only adds conversation guidance.
- Customer scoping as in the email path: the signed-in customer's email is the `from` identity passed to `make_context`.
- All app data under `data/web/` (gitignored): `data/web/store.db`, `data/web/app.db`, `data/web/checkpoints.db`. Store built from the fixtures on first start; `--reset` rebuilds all three.
- Traces for web turns go to `runs/web/<run_id>.jsonl` (same Tracer, same event format).
- "Remedy done" outcomes: `refunded`, `replaced`, `cancelled`, `escalated`, `refused`.
- Auto-close: 5 minutes with no customer message in `resolved`; message text exactly `This chat was closed.`
- Admin page is trusted and unauthenticated (local demo); "Sign in as" is a cookie, not authentication (spec non-goal).
- No em-dash characters anywhere (code, copy, docs).
- Synthetic data only; nothing leaves the machine except model calls to `.env`'s endpoint.
- Builder's calls decided here (record in DECISIONS.md in Task 6): one-escalation rule lasts one turn (fresh `ToolContext` per turn, as today); sessions in states other than `resolved` never time out; SSE implemented by server-side polling of `app.db` every 0.5 s; admin queue refreshes by polling the JSON API every 2 s.

## Review Focus

1. Customer A opens customer B's chat URL, session API, SSE stream or a trace URL: expect 404, identical to a missing session (Task 4 tests).
2. A second message while a turn is running, while awaiting approval, or on a closed session: expect 409 and no second agent turn; empty or whitespace-only text and text over 2000 characters: expect 400 (Task 3 and Task 4 tests).
3. SubAPI down or the model erroring mid-turn: the session must not stay locked; the busy flag clears and the customer sees `Sorry, something went wrong on our side. Please try again.` (Task 3 test).
4. Server restarted while an approval is pending: the item is still in the queue and Approve resumes the thread from `checkpoints.db` (Task 3 test with a fresh `ChatService` on the same files).
5. Admin double-clicks Approve, or decides an item already decided: the second decision is 409 and the thread is resumed exactly once (Task 3 test).

---

### Task 1: Chat turns on the LangGraph agent

**Files:**
- Modify: `support_resolver/agent/prompt.py`
- Modify: `support_resolver/agent/agent_langgraph.py` (`_agent`, `resume_langgraph`, new `run_chat_turn`)
- Test: `tests/test_chat_turn.py`

**Interfaces:**
- Produces:
  - `prompt.CHAT_SYSTEM_PROMPT: str` = `SYSTEM_PROMPT` plus a "Chat mode" block.
  - `prompt.chat_message(text: str, customer_email: str, first_turn: bool) -> str`: first turn `f"Signed-in customer: {customer_email}\n\n{text}"`, later turns the text alone.
  - `run_chat_turn(text: str, customer_email: str, ctx: ToolContext, settings: Settings, tracer: Tracer, *, checkpointer, thread_id: str, first_turn: bool, model: BaseChatModel | None = None) -> RunResult`
  - `resume_langgraph(..., system_prompt: str = SYSTEM_PROMPT)`: new keyword, default keeps CLI behaviour.
  - `_agent(ctx, settings, tracer, model, checkpointer, system_prompt: str = SYSTEM_PROMPT)`.

- [ ] **Step 1: Write the failing tests** in `tests/test_chat_turn.py`, using `ScriptedChatModel`, `InMemorySaver`, a store built with the Maya overrides from `tests/test_agent_langgraph.py`, and a fresh `make_context(conn, MAYA, None)` per turn:
  - `test_two_turns_share_history`: turn 1 scripted `[("send_reply", {"message": "Which order?", "kind": "clarification"})]`; turn 2 `[("get_order", {"order_id": "O-1042"})], [("issue_refund", {"order_id": "O-1042", "reason": "broken"})], [REPLY]`. Assert turn 1 `(outcome, stop_reason) == ("replied_only", "final")`, turn 2 `("refunded", "final")`, and the model's first input in turn 2 contains turn 1's text "Which order?" and both customer messages.
  - `test_chat_prompt_used`: the first `SystemMessage` the model receives equals `CHAT_SYSTEM_PROMPT`.
  - `test_first_turn_names_customer`: turn 1's human message starts with `"Signed-in customer: maya.k@example.com"`; turn 2's human message equals the raw text.
  - `test_chat_turn_pauses_and_resumes_with_chat_prompt`: turn asks `issue_refund` on O-1060 ($89) -> `stop_reason == "paused"`, one pending item; `resume_langgraph(..., system_prompt=CHAT_SYSTEM_PROMPT)` with approve and a scripted reply -> `outcome == "refunded"`, and the resumed model call's system message equals `CHAT_SYSTEM_PROMPT`.
  - `test_run_start_event`: the trace's `run_start` has `chat_turn == text`, `customer == MAYA`, `thread_id`.

- [ ] **Step 2: Run** `uv run pytest tests/test_chat_turn.py -v`. Expected: FAIL (ImportError on `run_chat_turn`, `CHAT_SYSTEM_PROMPT`).

- [ ] **Step 3: Implement.** The chat block says, in this order: this is a live chat with a customer who is already signed in (their email is in the first message); earlier turns are in the conversation; each customer message gets exactly one `send_reply`, which ends your turn, not the conversation; for a vague request ask a short clarifying question; after a remedy is done (refunded, replaced, cancelled, escalated or declined) ask whether there is anything else and mention they can close the chat with the Close chat button. `run_chat_turn` mirrors `run_ticket_langgraph` with a checkpointer: sets `ctx.pause_for_approval = True`, `config["configurable"] = {"thread_id": thread_id}`, writes `run_start` with `chat_turn`, `customer`, `model`, `max_steps`, `thread_id`, and calls `_segment` with one `HumanMessage(chat_message(...))`. Thread `system_prompt` through `_agent` into `create_agent`.

- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass (323 existing + 5 new).

- [ ] **Step 5: Commit** (after the user's go-ahead) `feat: chat turns on the LangGraph agent with a chat-mode prompt`.

---

### Task 2: App database and session state

**Files:**
- Create: `support_resolver/web/__init__.py`, `support_resolver/web/appdb.py`, `support_resolver/web/app_schema.sql`
- Test: `tests/test_web_appdb.py`

**Interfaces:**
- Produces (all take `path: Path` of `app.db` and open their own connection, WAL mode, `timeout=10`):
  - Schema: `sessions(id TEXT PK, customer_id TEXT, customer_email TEXT, state TEXT CHECK IN ('active','awaiting_approval','resolved','closed'), busy INTEGER DEFAULT 0, turns INTEGER DEFAULT 0, thread_id TEXT, created_at TEXT, last_customer_at TEXT)`; `messages(id INTEGER PK, session_id, role TEXT CHECK IN ('customer','agent','system'), text TEXT, run_id TEXT NULL, paused_run_id TEXT NULL, created_at TEXT)`; `approvals(id INTEGER PK, session_id, run_id TEXT, thread_id TEXT, approval_id INTEGER, interrupt_id TEXT, payload TEXT, status TEXT CHECK IN ('pending','approved','denied'), note TEXT NULL, created_at TEXT, decided_at TEXT NULL)`.
  - `init(path) -> None`
  - `open_session_for(path, customer_id: str, customer_email: str, now: str) -> dict` returns the customer's non-closed session or creates one (`id = secrets.token_urlsafe(9)`, `thread_id = f"web-{id}"`, state `active`).
  - `get_session(path, session_id) -> dict | None`
  - `add_message(path, session_id, role, text, now, run_id=None, paused_run_id=None) -> int`; a `customer` message also sets `last_customer_at`.
  - `messages_after(path, session_id, after_id: int) -> list[dict]`
  - `claim_turn(path, session_id) -> bool`: atomically `busy=0 -> 1` only when state in (`active`, `resolved`); increments `turns`.
  - `finish_turn(path, session_id, state: str) -> None`: sets state and `busy=0`.
  - `add_approval(path, session_id, run_id, thread_id, approval_id, interrupt_id, payload: dict, now) -> int`
  - `decide_approval(path, approval_row_id, decision: str, note, now) -> dict | None`: atomically `pending -> approved|denied`; returns the row or None if it was not pending.
  - `pending_for_run(path, run_id) -> list[dict]`, `approvals_for_run(path, run_id) -> list[dict]`
  - `queue(path) -> dict` with `pending` (oldest first) and `recent` (last 20 decided, newest first), each row with `payload` parsed.
  - `resolved_idle(path, cutoff: str) -> list[dict]`: sessions in `resolved`, not busy, with `last_customer_at < cutoff`.
  - `state_after(outcome: str, stop_reason: str) -> str`: `paused` -> `awaiting_approval`; outcome in the five remedy-done outcomes -> `resolved`; otherwise `active`.

- [ ] **Step 1: Write failing tests**: `test_open_session_reuses_open_one` (second call returns the same id; after the session is set `closed`, a new id); `test_claim_turn_is_exclusive` (second claim False until `finish_turn`; claim False in `awaiting_approval` and `closed`); `test_decide_approval_once` (second decide returns None); `test_queue_order` (two pending oldest first, decided moves to `recent`); `test_resolved_idle_cutoff`; `test_state_after` parametrized over `("refunded","final")->"resolved"`, `("pending_approval","paused")->"awaiting_approval"`, `("replied_only","final")->"active"`, `("refused","final")->"resolved"`, `("replied_only","model_error")->"active"`.
- [ ] **Step 2: Run** `uv run pytest tests/test_web_appdb.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** with `sqlite3` only; `app_schema.sql` loaded by `init` (`CREATE TABLE IF NOT EXISTS`). Ship the `.sql` in the wheel (it lives inside the package, hatch includes it).
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** (after go-ahead) with Task 3 as one milestone, see Task 3 Step 5.

---

### Task 3: ChatService: turns, approvals, resume, sweeper

**Files:**
- Create: `support_resolver/web/service.py`
- Test: `tests/test_web_service.py`

**Interfaces:**
- Consumes: Task 1 `run_chat_turn`, `resume_langgraph(system_prompt=CHAT_SYSTEM_PROMPT)`, `CHAT_SYSTEM_PROMPT`; Task 2 `appdb.*`; `store.seed.build_db`, `store.db.connect`, `tools.make_context`, `harness.pause.PendingApproval`.
- Produces:
  - `class ChatService(data_dir: Path, settings: Settings, model_factory: Callable[[], BaseChatModel | None] = lambda: None, clock: Callable[[], datetime] = datetime.now)`; attributes `store_path`, `app_path`, `checkpoint_path`. Constructor builds `store.db` from the fixtures only if missing, runs `appdb.init`, opens one `SqliteSaver` on `checkpoints.db` (`check_same_thread=False`).
  - `reset(data_dir: Path) -> None` (module function): deletes the three DB files.
  - `customers() -> list[dict]`: `id`, `name`, `email`, `order_count` from the store, ordered by name.
  - `post_message(session_id, text) -> int` validates and stores the customer message, claims the turn, returns the message id. Raises `ValueError` (empty, whitespace, over 2000 chars) or `Conflict` (claim failed). Does not run the agent.
  - `run_turn(session_id) -> None` (sync; the API runs it in a background task): run id `f"web-{session_id}-{turns}"`, tracer in `settings.runs_dir / "web"`, fresh store connection and `make_context(conn, email, None, tool_timeout_s=...)`, `run_chat_turn(..., first_turn=(turns == 1))`. On `final` or `paused`: add the reply (the holding reply when paused) as an `agent` message with `run_id`. On `paused`: one `approvals` row per `result.pending`. Any other stop reason or any exception: add the agent message `Sorry, something went wrong on our side. Please try again.` with the run id. Always `finish_turn(state_after(...))` in a `finally` (exception -> `active`).
  - `decide(approval_row_id, decision: "approve" | "deny", note: str | None) -> str | None` (fast, synchronous): `decide_approval` or raise `Conflict`; returns the `run_id` to resume when no other item of that run is still pending, else None. The caller then runs `resume(run_id)` (the API in a background task).
  - `resume(run_id) -> None` (sync, background): rebuilds `PendingApproval`s from the run's approval rows, decisions `{approval_id: (decision, note)}`, segment id `f"{run_id}-resume"` (`-resume-2` if that trace exists), `resume_langgraph(..., system_prompt=CHAT_SYSTEM_PROMPT, ticket={"from": email})`; adds the reply as an `agent` message with `run_id=<segment id>`, `paused_run_id=run_id`; new pause adds approvals again; `finish_turn(state_after(...))`; same error message and `active` on failure.
  - `close(session_id) -> None`: only from `resolved` (else `Conflict`); adds system message `This chat was closed.`, state `closed`.
  - `sweep() -> int`: closes every `resolved_idle(cutoff = clock() - 5 min)` session the same way, returns the count.
  - `class Conflict(Exception)`.

- [ ] **Step 1: Write failing tests** with a `ScriptedChatModel` per call via `model_factory`, `tmp_path` data dir, Maya overrides applied by building `store.db` in the fixture before constructing the service (constructor skips the build when it exists):
  - `test_turn_refund_resolves_session`: post "O-1042 broke, refund please", `run_turn` with the refund script; messages are customer then agent with a `run_id`; state `resolved`; `busy == 0`; refund row in the store.
  - `test_second_message_while_busy_conflicts`: after `post_message`, a second `post_message` raises `Conflict`.
  - `test_gated_refund_pauses_then_approve_resumes`: $89 refund -> state `awaiting_approval`, holding reply message, one pending approval; `post_message` raises `Conflict`; `resume(decide(row, "approve", None))` -> new agent message with `paused_run_id` set, state `resolved`, refund of 89.0 in the store.
  - `test_deny_note_reaches_model`: `resume(decide(row, "deny", "Item was used"))`; the resumed model input contains "Item was used"; outcome state `resolved` (refused).
  - `test_double_decision_conflicts_and_resumes_once`: second `decide` on the same row raises `Conflict`; the store has one refund and the model factory was called once for the resume.
  - `test_model_error_unlocks_session`: model raises `RuntimeError`; agent message equals the sorry text; state `active`; `busy == 0`; a new `post_message` succeeds.
  - `test_restart_keeps_pending_approval`: pause, build a new `ChatService` on the same `data_dir`, `resume(decide(row, "approve", None))` on it -> refund done, state `resolved`.
  - `test_sweep_closes_idle_resolved`: clock at T; resolve a session; clock T+4 min -> `sweep() == 0`; T+6 min -> 1, last message `This chat was closed.`, state `closed`; an `active` session is not closed.
  - `test_customer_scoping_uses_session_email`: a session for a different customer asking about O-1042 gets the tool's not-found result (assert in the trace's `tool_call` result), no refund.
  - `test_validation`: `""`, `"   "`, and `"x" * 2001` raise `ValueError`.
- [ ] **Step 2: Run** `uv run pytest tests/test_web_service.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** as specified. One store connection per turn or resume, closed in `finally`. Timestamps from `clock()` as ISO seconds.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** (after go-ahead) Tasks 2 and 3: `feat: web app data layer and chat service (turns, approvals, resume, sweeper)`.

---

### Task 4: FastAPI app, routes and CLI entry point

**Files:**
- Modify: `pyproject.toml` (deps `fastapi`, `uvicorn`; dev dep `httpx`; script `support-resolver-web = "support_resolver.web.app:main"`)
- Create: `support_resolver/web/app.py`, `support_resolver/web/events.py`
- Test: `tests/test_web_api.py`, `tests/test_web_events.py`

**Interfaces:**
- Consumes: Task 3 `ChatService`, `Conflict`, `reset`.
- Produces:
  - `create_app(service: ChatService, *, sweep_every_s: float = 30.0) -> FastAPI`; the lifespan starts an asyncio task calling `service.sweep()` (in a thread) every `sweep_every_s`.
  - `main(argv=None)`: `--host 127.0.0.1`, `--port 8000`, `--reset`; loads settings, builds `ChatService(Path("data/web"), settings)`, runs uvicorn.
  - `events.session_stream(service, session_id, after_id: int, poll_s: float = 0.5, max_polls: int | None = None) -> AsyncIterator[str]`: yields SSE frames `event: message\ndata: <json>\n\n` per new message and `event: state\ndata: {"state":..,"busy":..}\n\n` whenever state or busy changes; stops after `max_polls` (tests) or when the session is `closed` and drained.
  - Cookie `customer_id`. `owned(request, sid) -> dict` returns the session or raises 404 when missing or owned by another customer.
  - Routes (JSON unless noted):
    - `GET /api/customers`; `POST /api/signin {customer_id}` sets the cookie (404 if unknown).
    - `POST /api/sessions` -> the open session for the cookie's customer (401 without cookie).
    - `GET /api/sessions/{sid}` -> session plus messages (owned).
    - `POST /api/sessions/{sid}/messages {text}` -> 202 and schedules `service.run_turn` as a background task; 400 on `ValueError`, 409 on `Conflict`, 404 if not owned.
    - `POST /api/sessions/{sid}/close` (owned; 409 unless resolved).
    - `GET /api/sessions/{sid}/events?after=N` -> `text/event-stream` from `session_stream` (owned).
    - `GET /api/sessions/{sid}/messages/{mid}/trace` -> `{"segments": [{"run_id", "events": [...]}, ...], "totals": {...}}`: the paused segment first when `paused_run_id` is set, then the message's run; events read from `runs/web/<run_id>.jsonl`. 404 when the message is not in that session or has no run.
    - Admin (no cookie): `GET /api/admin/approvals` -> `queue()`, each pending item enriched with the order's items and its prior refunds and replacements from the store, plus the session's last 4 messages; `POST /api/admin/approvals/{id} {decision, note}` -> 202, calls `service.decide` synchronously (a double click gets 409 at once) and schedules `service.resume(run_id)` as a background task when it returns a run id; `GET /api/admin/sessions/{sid}` and `GET /api/admin/sessions/{sid}/messages/{mid}/trace`, no ownership check.
    - Pages (HTML files from Task 5): `GET /`, `GET /chat/{sid}`, `GET /admin/approvals`, `GET /admin/sessions/{sid}`; `/static` mount.

- [ ] **Step 1: Write failing tests** with `TestClient(create_app(service, sweep_every_s=3600))` and a scripted model factory (background tasks run before `TestClient` returns):
  - `test_signin_and_open_session`, `test_open_session_requires_cookie` (401).
  - `test_message_runs_turn`: POST message -> 202; GET session shows the agent reply.
  - `test_other_customer_gets_404` for session GET, message POST, events, trace, close (sign in as a second customer on a second client).
  - `test_message_validation_400` (empty, whitespace, 2001 chars) and `test_message_while_awaiting_409`.
  - `test_trace_endpoint_segments`: after a pause and approve, the resumed message's trace has two segments, the first ending in a `paused` event.
  - `test_admin_queue_card_fields`: pending item has `payload.policy_summary`, `payload.reason`, `payload.amount`, `items`, `prior_remedies`, `recent_messages`.
  - `test_admin_double_decide_409`.
  - `test_close_only_when_resolved`.
  - In `tests/test_web_events.py`: `test_stream_yields_new_messages_and_state` (run `session_stream(..., max_polls=2)` with `asyncio.run`, assert one `event: message` frame per message after `after_id` and a `event: state` frame).
- [ ] **Step 2: Run** `uv run pytest tests/test_web_api.py tests/test_web_events.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** `uv add fastapi uvicorn` and `uv add --dev httpx`. Background work via FastAPI `BackgroundTasks` (sync callables run in the threadpool). Map `Conflict` -> 409, `ValueError` -> 400.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** (after go-ahead) `feat: FastAPI chat app API, SSE stream and support-resolver-web command`.

---

### Task 5: Pages: sign in, chat with trace panel, admin queue

**Files:**
- Create: `support_resolver/web/static/index.html`, `chat.html`, `admin.html`, `style.css`, `chat.js`, `admin.js`
- Test: `tests/test_web_pages.py`

**Interfaces:**
- Consumes: Task 4 routes only.

- [ ] **Step 1: Write failing tests**: each page route returns 200 `text/html` and contains its marker id (`id="customer-list"`, `id="chat-log"`, `id="trace-panel"`, `id="approval-queue"`); `/static/chat.js` returns 200.
- [ ] **Step 2: Run** `uv run pytest tests/test_web_pages.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Clean and readable, no framework:
  - `index.html`: "Sign in as" list (name, email, order count) and three example openers shown as text: "My order arrived broken, can I get a refund?", "Where is my last order?", "I'd like to cancel an order I placed yesterday." Start a chat -> `POST /api/signin`, `POST /api/sessions`, go to `/chat/{sid}`.
  - `chat.html` + `chat.js`: message log; an agent message with a `run_id` gets a **Trace** button that opens `#trace-panel` (each model call: step, tokens, latency, cost, requested tools, text; each tool call: name, arguments, result, latency; totals; segment headers when there are two). Input and Send disabled while `busy` or `awaiting_approval`, with a banner: "The assistant is replying..." / "A team member is reviewing this request. You can keep this page open; the reply will appear here." In `resolved` a **Close chat** button. In `closed` the input is hidden. Uses `EventSource('/api/sessions/{sid}/events?after=N')`. `?readonly=1` mode (used by `/admin/sessions/{sid}`) hides the input and calls the admin endpoints.
  - `admin.html` + `admin.js`: pending cards oldest first (customer and order, items, amount requested, prior refunds and replacements, policy summary, the agent's reason, last messages, link to the read-only session), note textarea, **Approve** and **Deny** (buttons disable on click; a 409 shows "Already decided"); "Recent decisions" list below; refresh every 2 s.
- [ ] **Step 4: Run** `uv run pytest -q`; then manual check: `uv run support-resolver-web --reset`, open `http://127.0.0.1:8000`, sign in, send "O-xxxx arrived broken, refund please" for a fixture order over $50, approve in `/admin/approvals` in a second tab, confirm the chat updates without refresh and the Trace panel shows both segments.
- [ ] **Step 5: Commit** (after go-ahead) Tasks 4-5 if not yet committed, else `feat: chat, admin and sign-in pages with trace panel`.

---

### Task 6: Docs and live check

**Files:**
- Modify: `README.md` (new "## Web chat app" section after "Pausing for approval": start SubAPI first, `uv run support-resolver-web [--reset]`, the three pages, the lifecycle diagram from the spec, what is and isn't authentication; add `support_resolver/web/` to the repo map), `DECISIONS.md` (dated entry with the builder's calls from Global Constraints and why), `CLAUDE.md` (command line for `support-resolver-web`), `.gitignore` (`data/web/`).
- Test: `tests/test_live.py` (one `@pytest.mark.live` test: `ChatService` on a tmp dir, one turn "What is your refund window?" -> `outcome replied_only`, state `active`, reply mentions "30").

- [ ] **Step 1: Write the live test**, run `uv run pytest -m live -k web -v` with SubAPI up. Expected: PASS.
- [ ] **Step 2: Live demo script** by hand (record results in DECISIONS.md): small refund auto-done and session resolves; $89-style refund pauses, approve resumes over SSE; deny with a note is passed on; another customer's session URL is 404; resolved session closes after 5 minutes.
- [ ] **Step 3: Update docs** as listed; check no em-dashes: `grep -rnP "\x{2014}" README.md DECISIONS.md support_resolver/web` returns nothing.
- [ ] **Step 4: Run** `uv run pytest -q` and `uv run run-evals --only refund` (unchanged results).
- [ ] **Step 5: Commit** (after go-ahead) `docs: web chat app in README, decisions, live check`.
