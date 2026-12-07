# Follow-up questions (saved sessions) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `run.py` saves each investigation as a session, and `run.py --continue <id> "question"` answers follow-up questions on it, in both loops.

**Architecture:** Each loop gains a `history` argument (the saved conversation, as JSON text) and exposes the conversation after a run as `trace.conversation`. `incident_agent/session.py` saves and loads sessions on disk, checks they match the current backend/model/loop, and runs a follow-up through `runner.run_investigation`. `run.py` is a thin CLI over it.

**Tech Stack:** Python 3.12, PydanticAI 2.78.0 (`ModelMessagesTypeAdapter`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-11-wednesday-follow-ups-design.md`

## Global Constraints

- Sessions live in `sessions/<session-id>/` with `session.json` and `messages.json`; `sessions/` is gitignored.
- `<session-id>` = `<incident folder name>-<YYYYmmdd-HHMMSS>`, the same stem as the investigation's trace in `traces/`.
- Follow-up default step cap: 8 model calls; at the cap one forced answer with tools off.
- Follow-ups use today's `SYSTEM_PROMPT` and `system.md` in both loops (never the saved one).
- A session is saved whenever a run returns a trace (also forced/empty reports); a run that raises saves nothing.
- A saved conversation that ends on a request with no reply has that request dropped before the follow-up is added.
- Continuing with a different backend, model or loop, a missing incident folder, a missing session or an unreadable `messages.json` → `SessionError` with a one-line message; `run.py` prints it and exits 2. Never a stack trace.
- Writes are atomic: temp file in the same folder, then `os.replace`.
- The eval runner does not save sessions.
- Tests make no network or model calls. Run with `.venv/bin/python -m pytest -q`.
- Commit messages end with the repo's `Co-Authored-By:` and `Claude-Session:` lines.

## Review Focus

1. `--continue` given a folder path (`sessions/worker-hang-20261211-103000/`, trailing slash) instead of a bare id resolves to the same session (Task 3 test `test_session_ref_can_be_id_or_path`).
2. A second follow-up is numbered 2 and its trace does not overwrite the first's (Task 3 test `test_follow_ups_are_numbered`).
3. A follow-up after a **forced** report still sees that report in the conversation (Task 1 test `test_raw_forced_report_is_in_the_conversation`; Task 2 test `test_pydantic_conversation_after_forced_report`).
4. A hand-edited or truncated `messages.json` gives a `SessionError`, not a traceback (Task 3 test `test_unreadable_messages_is_a_session_error`).
5. "Cost of the session so far" ignores turns whose cost is unknown (`None`) instead of crashing (Task 3 test `test_session_cost_skips_unknown`).

---

### Task 1: Raw loop: conversation out, history in

**Files:**
- Modify: `incident_agent/loop.py` (Trace, prompts, `investigate`)
- Test: `tests/test_loop.py`

**Interfaces:**
- Produces (in `incident_agent/loop.py`):
  - `Trace` new fields: `kind: str = 'investigation'` (`'follow-up'` for follow-ups), `session_id: str = ''`, `question: str = ''`. New **non-field** attribute `trace.conversation: Optional[str]` (JSON text of the loop's message list; set by the loop; not in `asdict`/`to_json`).
  - `FOLLOW_UP_PROMPT` (a `str.format` template with `{question}`): this is a follow-up question about the investigation above; answer it directly; use what you already found first and call tools only for evidence you don't have; quote evidence as before; no need to repeat the full report format unless asked.
  - `FOLLOW_UP_FINALISE_PROMPT`: step limit reached, answer the follow-up now with the evidence you have.
  - `investigate(client, model, incident, report=None, max_steps=15, backend='', tool_settings=None, history: Optional[str] = None) -> Trace`. With `history`: `report` is the follow-up question; messages = the loaded list with message 0 replaced by today's system prompt, trailing unanswered `user` message dropped, all loaded tool results shortened as old, then `{'role': 'user', 'content': FOLLOW_UP_PROMPT.format(question=report)}`; the cap prompt is `FOLLOW_UP_FINALISE_PROMPT`; `trace.kind = 'follow-up'`, `trace.question = report`. Without `history`: as today, `trace.question` = the report used.
  - The final reply (normal or forced) is appended as `{'role': 'assistant', 'content': <report>}` before `trace.conversation` is set.

- [ ] **Step 1: Write the failing tests** (reuse `FakeClient`, `reply`, `incident`):
  - `test_raw_conversation_ends_with_the_report`: a run with one tool call then `'## Summary\nDone.'` → `json.loads(trace.conversation)[-1] == {'role': 'assistant', 'content': '## Summary\nDone.'}`; `'conversation' not in json.loads(trace.to_json())`.
  - `test_raw_forced_report_is_in_the_conversation`: `max_steps=1`, tool call then forced `'## Summary\nForced.'` → last message is that assistant report.
  - `test_raw_follow_up_sees_earlier_findings`: run once; then `investigate(client2, ..., report='why not a deploy?', history=trace.conversation, max_steps=8)` with `client2` replying `'Because the revision did not change.'` → `client2.requests[0]['messages']` contains the first run's tool result text (`'Connection to broker lost'`), the first report, and a last user message containing `'why not a deploy?'`; `trace2.kind == 'follow-up'`, `trace2.question == 'why not a deploy?'`, `trace2.stop_reason == 'answered'`.
  - `test_raw_follow_up_uses_todays_system_prompt`: history whose message 0 is `{'role': 'system', 'content': 'OLD PROMPT'}` → the request's message 0 is today's `SYSTEM_PROMPT.format(system_map=...)`.
  - `test_raw_follow_up_drops_an_unanswered_request`: history ending with `{'role': 'user', 'content': 'dangling'}` → `'dangling'` is not in the request.
  - `test_raw_follow_up_can_call_tools_and_is_capped`: follow-up with `max_steps=1` that calls a tool → one tool step, then a forced answer whose request ends with `FOLLOW_UP_FINALISE_PROMPT`.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q tests/test_loop.py` — Expected: the 6 new tests FAIL.
- [ ] **Step 3: Implement** as in Interfaces.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** — `git add incident_agent/loop.py tests/test_loop.py && git commit -m "Raw loop: keep the report in the conversation; continue from saved history"`

---

### Task 2: PydanticAI loop: conversation out, history in

**Files:**
- Modify: `incident_agent/agent.py` (`_investigate`, `investigate`)
- Modify: `incident_agent/runner.py` (`run_investigation(..., history=None)` passed to both loops)
- Test: `tests/test_agent.py`

**Interfaces:**
- Consumes: Task 1's `Trace` fields, `FOLLOW_UP_PROMPT`, `FOLLOW_UP_FINALISE_PROMPT`.
- Produces: `agent.investigate(config, incident, report=None, max_steps=15, model=None, tool_settings=None, history: Optional[str] = None) -> Trace`; `trace.conversation` = `ModelMessagesTypeAdapter.dump_json(messages).decode()` of the final messages (`result.all_messages()`, or the captured messages plus the forced answer). With `history`: `message_history = ModelMessagesTypeAdapter.validate_json(history)` minus a trailing `ModelRequest` with no `ModelResponse` after it; the prompt is `FOLLOW_UP_PROMPT.format(question=report)`; forced answer uses `FOLLOW_UP_FINALISE_PROMPT`; `kind`/`question` as in Task 1. `runner.run_investigation(config, loop, incident, report=None, max_steps=15, history: Optional[str] = None) -> Trace`.

- [ ] **Step 1: Write the failing tests** (reuse `scripted`):
  - `test_pydantic_conversation_round_trips`: a run with a tool call then a report → `ModelMessagesTypeAdapter.validate_json(trace.conversation)` works and its last message is a `ModelResponse` whose text is the report.
  - `test_pydantic_conversation_after_forced_report`: `max_steps=1` with a tool call, forced reply `'## Summary\nForced.'` → the conversation's last `ModelResponse` text is `'## Summary\nForced.'`.
  - `test_pydantic_follow_up_sees_earlier_findings`: second `investigate(..., report='why not a deploy?', history=trace.conversation)` with a scripted model → the first request it receives contains the earlier tool return content and the earlier report, and the follow-up question; `kind == 'follow-up'`; `stop_reason == 'answered'`.
  - `test_pydantic_gemini_signature_survives`: a history whose `ToolCallPart` has `provider_details={'thought_signature': 'sig-123'}` → after `validate_json`/`dump_json` in a follow-up, `'sig-123'` is in `trace2.conversation`.
  - `test_pydantic_follow_up_drops_an_unanswered_request`: a history ending with a `ModelRequest` (`UserPromptPart('dangling')`) → `'dangling'` is not in what the model receives.
  - `test_runner_passes_history`: monkeypatch `agent.investigate` to record its kwargs → `run_investigation(..., history='[]')` passes `history='[]'` (and the same for the raw loop).
- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q tests/test_agent.py tests/test_runner.py` — Expected: new tests FAIL.
- [ ] **Step 3: Implement** as in Interfaces.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** — `git add incident_agent/agent.py incident_agent/runner.py tests/test_agent.py tests/test_runner.py && git commit -m "PydanticAI loop: expose the conversation; continue from saved history"`

---

### Task 3: Sessions on disk (`incident_agent/session.py`)

**Files:**
- Create: `incident_agent/session.py`
- Test: `tests/test_session.py`

**Interfaces:**
- Consumes: `Trace` (with `conversation`, `kind`, `question`, `cost_usd`, `stop_reason`), `runner.run_investigation(..., history=)`, `Incident`, `LLMConfig`.
- Produces:
  - `SESSIONS_DIR = Path('sessions')`; `class SessionError(Exception)`.
  - `save_investigation(trace, incident_arg: str, config, loop: str, trace_path: Path, sessions_dir=SESSIONS_DIR) -> Path` — creates `sessions/<trace_path.stem>/`, writes `messages.json` (= `trace.conversation`) then `session.json` (`id`, `incident` = `incident_arg`, `backend`, `model`, `loop`, `created`, `turns=[turn]`; turn = `{kind, question, trace: str(trace_path), cost_usd, stop_reason}`), sets `trace.session_id`, returns the folder.
  - `load_session(ref: str, sessions_dir=SESSIONS_DIR) -> Tuple[Path, dict, str]` — `ref` is an id or a folder path; returns (folder, meta, messages text). Missing → `SessionError("No session 'x' in sessions/. ...")`.
  - `check_compatible(meta: dict, config, loop: str) -> None` — mismatch → `SessionError` naming both, e.g. `"This session was made with gemini/gemini-4-hydrogen, loop=pydantic; .env now gives subapi/claude, loop=pydantic. Set LLM_BACKEND/…/AGENT_LOOP to match."`.
  - `continue_session(ref: str, question: str, config, loop: str, max_steps: int = 8, sessions_dir=SESSIONS_DIR, traces_dir=Path('traces'), run=run_investigation) -> Tuple[Trace, Path]` — load, check, check `Path(meta['incident'])` exists, `run(config, loop, Incident(...), report=question, max_steps=max_steps, history=messages)`, write the trace to `traces/<id>-followup-<n>.json` (n = follow-up turns so far + 1), replace `messages.json`, append the turn, return (trace, trace path).
  - `session_cost(meta: dict) -> Optional[float]` — sum of known turn costs; `None` when no turn has one.
  - `_write_atomic(path: Path, text: str)` (temp file in the same folder + `os.replace`).
  - Unreadable `messages.json` / `session.json` (bad JSON, or the loop rejects it) → `SessionError("Session <id> could not be read (...)")`.

- [ ] **Step 1: Write the failing tests** in `tests/test_session.py` (a fake `run` that returns a `Trace` with `conversation='["m"]'`, `cost_usd=0.01`, records its kwargs; `tmp_path` for `sessions_dir`/`traces_dir`; `incident` fixture from `tests/test_loop.py`):
  - `test_save_then_load`: after `save_investigation`, `load_session(id)` returns meta with 1 turn (`kind == 'investigation'`) and messages == `trace.conversation`.
  - `test_session_ref_can_be_id_or_path`: `load_session(id)`, `load_session(str(folder))` and `load_session(str(folder) + '/')` give the same folder.
  - `test_continue_passes_history_and_question`: `continue_session(id, 'why?', ...)` → the fake `run` got `history == trace.conversation`, `report == 'why?'`, `max_steps == 8`; meta has 2 turns; `messages.json` now holds the follow-up's conversation.
  - `test_follow_ups_are_numbered`: two follow-ups → traces `<id>-followup-1.json` and `<id>-followup-2.json` both exist.
  - `test_mismatch_is_refused`: other backend, other model, other loop → `SessionError` mentioning both settings; the fake `run` not called.
  - `test_missing_session_and_incident`: unknown id → `SessionError`; session whose `incident` folder was deleted → `SessionError` containing `'incident'`.
  - `test_unreadable_messages_is_a_session_error`: `messages.json` = `'[{"trunc'` with the real raw loop's `run` → `SessionError` (raw loop: `json.loads` fails); same with the PydanticAI loop.
  - `test_atomic_write_keeps_old_file`: monkeypatch `os.replace` to raise → `session.json` content unchanged, no temp file left behind.
  - `test_session_cost_skips_unknown`: turns with costs `0.2`, `None`, `0.05` → `0.25`; all `None` → `None`.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q tests/test_session.py` — Expected: FAIL (`ModuleNotFoundError`).
- [ ] **Step 3: Implement** as in Interfaces. Loop errors parsing the history (`json.JSONDecodeError`, `pydantic.ValidationError`) are caught in `continue_session` and re-raised as `SessionError`.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** — `git add incident_agent/session.py tests/test_session.py && git commit -m "Sessions: save an investigation, load it, continue with a follow-up"`

---

### Task 4: `run.py --continue`, gitignore, README

**Files:**
- Modify: `run.py`, `.gitignore`, `README.md` ("Run the agent": follow-up questions)
- Test: `tests/test_run.py` (new)

**Interfaces:**
- Consumes: Task 3 (`save_investigation`, `continue_session`, `session_cost`, `SessionError`).
- Produces: `run.py <incident> [--report R] [--max-steps N]` → as today, then saves the session and prints `Session saved: sessions/<id>` and `Ask a follow-up: .venv/bin/python run.py --continue <id> "your question"`. `run.py --continue <id> "<question>" [--max-steps N]` (default 8) → prints the steps (same printer as a run), the answer, `cost <this follow-up>` and `session so far <session_cost>`; `SessionError` → prints `Session error: <msg>`, exit 2. `incident` becomes optional (required unless `--continue`).

- [ ] **Step 1: Write the failing tests** (monkeypatch `run.run_investigation` and `run.load_config` / `load_agent_loop` with fakes; `chdir` into `tmp_path` with a copied tiny incident):
  - `test_run_saves_a_session_and_prints_the_hint`: `main([incident])` → exit 0; `sessions/<stem>/session.json` exists; output contains `'run.py --continue '`.
  - `test_continue_prints_answer_and_costs`: then `main(['--continue', id, 'why?'])` → exit 0; output contains the fake answer, `'session so far'`.
  - `test_continue_error_exits_2`: `main(['--continue', 'nope', 'why?'])` → exit 2, output starts with `'Session error:'`, no `'Traceback'`.
  - `test_sessions_are_gitignored`: `'sessions/'` is a line in `.gitignore`.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q tests/test_run.py` — Expected: FAIL.
- [ ] **Step 3: Implement**; README: a short "Follow-up questions" subsection with both commands and the mismatch rule.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** — `git add run.py .gitignore README.md tests/test_run.py && git commit -m "run.py --continue: follow-up questions on a saved investigation"`

---

### Task 5: Real run and write-up (needs the user's OK: paid calls)

**Files:**
- Modify: `DECISIONS.md` (`## 2026-12-11: Context and state; follow-up questions (week 2, Wednesday)`)

- [ ] **Step 1: Ask the user** before running (≈ $0.40 on Gemini; SubAPI gateway must be running).
- [ ] **Step 2: Run on each backend** (`LLM_BACKEND=subapi`, then `gemini`): `run.py fixtures/incidents/worker-hang`, then `run.py --continue <id> "Why do you think it's not a deploy?"`, then `run.py --continue <id> "Check the worker logs after 2026-11-20T06:00Z. Did anything change?"`.
- [ ] **Step 3: Read the traces**: did the answers use earlier findings, how many tools did follow-ups call, cost per follow-up vs the investigation.
- [ ] **Step 4: Write DECISIONS.md**: (a) system prompt vs fetched on demand — what is in `SYSTEM_PROMPT` and why, what tools fetch; (b) context shortening — `MAX_TOOL_RESULT_CHARS=12_000`, `KEEP_FULL_ROUNDS=2`, `OLD_RESULT_CHARS=1_200` and why; (c) sessions: options, choice, the builder-check decisions, results table.
- [ ] **Step 5: Commit** — `git add DECISIONS.md && git commit -m "DECISIONS: Wednesday context and state; follow-up questions"`
