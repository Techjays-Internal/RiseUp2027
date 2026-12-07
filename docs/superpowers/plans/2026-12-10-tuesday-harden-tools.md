# Tuesday tool hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tools fail gracefully in both agent loops (timeouts, retries with backoff, catch-all,
tolerant loader), shown in real runs by 5 separate failure fixtures.

**Architecture:** A new `incident_agent/harness.py` wraps every tool call and returns a
`ToolOutcome` (never raises). The raw loop uses the harness's own thread timeout; the PydanticAI
loop uses `Agent(tool_timeout=...)` and the harness for retries only. `Incident` loads bad data
without crashing. Faults for the failure fixtures come from `faults.json`, applied only by the
harness.

**Tech Stack:** Python 3.12, PydanticAI 2.78.0 (`pydantic-ai-slim[openai]`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-10-tuesday-harden-tools-design.md`

## Global Constraints

- Settings from env with defaults: `TOOL_TIMEOUT_SECONDS=10`, `TOOL_MAX_RETRIES=2`, `TOOL_BACKOFF_SECONDS=0.5`; waits are `backoff * 2**(retry-1)` (0.5 s, 1 s). No jitter (deterministic tests).
- No stack trace ever reaches the model; an internal error message is at most 200 characters of `<ExceptionType>: <message>`.
- Every failure message says what happened **and** what to do, in one line.
- Timeouts are not retried. `ToolError` (bad call) is not retried. Only `TransientToolError` is retried.
- The model never sees `faults.json` or `expected.json`.
- The 12 existing fixtures stay byte-identical after running the generator; the default eval run stays those 12 cases.
- Tests make no network or model calls. Unit tests use tiny timeouts/backoff (patch `sleep`).
- Commit messages end with the repo's `Co-Authored-By:` and `Claude-Session:` lines.
- Run tests with `.venv/bin/python -m pytest -q`.

## Review Focus

1. A hung tool thread must not delay the rest of the run or process exit: a raw-loop run over a hang fault finishes in under `timeout + 2 s` (Task 3 test `test_raw_loop_hang_does_not_block_the_run`).
2. Fault call counters start at 1 for every new `Incident`, so a second run of the same fixture behaves like the first (Task 2 test `test_fault_counters_are_per_incident`).
3. An exception whose message is a long multi-line traceback reaches the model as one line of at most 200 chars, with no `Traceback` text (Task 2 test `test_internal_error_is_one_short_line`).
4. A log line that is valid JSON but not an object (`[]`, `"x"`, `3`) is skipped and counted, not a crash (Task 1 test `test_non_object_log_lines_are_skipped`).
5. An empty `logs.jsonl` (0 lines) loads; `query_logs` returns 0 matches and empty coverage (Task 1 test `test_empty_log_file_loads`).

---

### Task 1: Error types and tolerant loader

**Files:**
- Modify: `incident_agent/tools.py` (error classes, `Incident.__init__`, `query_logs`, `get_service_status`, `get_queue_status`)
- Test: `tests/test_loader.py` (new; reuse the `incident` fixture pattern from `tests/test_loop.py`)

**Interfaces:**
- Produces (in `incident_agent/tools.py`):
  - `class ToolError(Exception)` (exists): the call was wrong. Not retried.
  - `class ToolUnavailable(ToolError)`: the tool failed, not the model's fault.
  - `class TransientToolError(ToolUnavailable)`: may go away; retried.
  - `class ToolTimeout(ToolUnavailable)`.
  - `Incident` attributes: `logs: Optional[List[dict]]` (None when `logs.jsonl` is missing), `unreadable_log_lines: int`, `load_errors: Dict[str, str]` (key = file name), `faults: Dict[str, dict]` (from `faults.json`, `{}` if absent; invalid `faults.json` raises at load: it is test infrastructure).
  - `get_queue_status` with no `queue.json` now raises `ToolUnavailable` (same message as today).

- [ ] **Step 1: Write the failing tests** in `tests/test_loader.py`:
  - `test_bad_log_lines_are_skipped_and_counted`: logs.jsonl with one good line, one `{not json`, one `{"severity":"INFO","kind":"app","message":"x"}` (no timestamp), one cut-off line `{"timestamp": "2026-` → `len(incident.logs) == 1`, `incident.unreadable_log_lines == 3`.
  - `test_query_logs_warns_about_skipped_lines`: same data → `query_logs(incident)['warning'] == '3 log lines could not be read and were skipped; the logs may be incomplete.'`; with clean data there is no `'warning'` key.
  - `test_non_object_log_lines_are_skipped`: lines `[]`, `"x"`, `3` → `unreadable_log_lines == 3`.
  - `test_empty_log_file_loads`: empty `logs.jsonl` → `query_logs(incident)` gives `total_matches == 0` and `log_coverage == []`.
  - `test_missing_log_file_makes_query_logs_unavailable`: no `logs.jsonl` → `Incident` loads; `query_logs` raises `ToolUnavailable` whose message contains `'logs are unavailable'`.
  - `test_missing_service_file_gives_partial_status`: no `service.json` → `get_service_status(incident)` has `recent_deploys` and `unavailable == {'service': ...}` with `'service.json could not be read'` in the text.
  - `test_both_status_files_broken_raises`: `service.json` missing and `deploys.json` = `{bad` → `ToolUnavailable`.
  - `test_invalid_queue_file_raises`: `queue.json` = `{bad` → `get_queue_status` raises `ToolUnavailable` with `'queue snapshot could not be read'`.
  - `test_missing_report_still_fails`: no `report.txt` → `Incident(path)` raises `FileNotFoundError`.
  - `test_faults_are_loaded_but_not_required`: no `faults.json` → `incident.faults == {}`; with `{"query_logs": {"hang_on_calls": [1]}}` → loaded as-is.

- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q tests/test_loader.py` — Expected: FAIL (`ImportError: ToolUnavailable` / assertion errors).

- [ ] **Step 3: Implement** in `incident_agent/tools.py`. A log line is kept only if it parses to a `dict` with `timestamp`, `severity` and `kind`. `_coverage([])` returns `[]`. Optional JSON files are read by one helper `_read_optional(path) -> Tuple[Optional[Any], Optional[str]]` that returns `(data, None)` or `(None, '<file> could not be read (<reason>)')`; a missing file is reason `'missing'`. Messages: `query_logs` unavailable → `'The logs are unavailable (logs.jsonl could not be read). Use get_service_status and get_queue_status, and say in the report that logs could not be checked.'`

- [ ] **Step 4: Run** `.venv/bin/python -m pytest -q` — Expected: all pass (133 existing + new).

- [ ] **Step 5: Commit** — `git add incident_agent/tools.py tests/test_loader.py && git commit -m "Tolerant loader: skip bad log lines, partial status, tool error types"`

---

### Task 2: The harness (`call_tool`)

**Files:**
- Create: `incident_agent/harness.py`
- Test: `tests/test_harness.py`

**Interfaces:**
- Consumes: Task 1 error classes, `Incident.faults`, `run_tool(incident, name, arguments)` from `tools.py`.
- Produces (in `incident_agent/harness.py`):
  - `@dataclass(frozen=True) class ToolSettings: timeout: Optional[float] = 10.0; max_retries: int = 2; backoff: float = 0.5`
  - `def load_tool_settings(env=None) -> ToolSettings` (reads the three env vars).
  - `@dataclass class ToolOutcome: result: Any = None; error: Optional[str] = None; kind: str = 'ok'  # 'ok' | 'bad_call' | 'failed'; attempts: int = 0; timed_out: bool = False; retry_errors: List[str] = field(default_factory=list)` with `def trace_fields(self) -> dict` returning `{'attempts', 'timed_out', 'retry_errors'}`.
  - `def call_tool(incident, name: str, arguments: dict, settings: ToolSettings, sleep=time.sleep) -> ToolOutcome` — never raises.
  - `def timeout_message(name: str, seconds: float) -> str` → `f"{name} timed out after {seconds:g} s. Narrow the query (shorter start/end window, a 'contains' filter, or a smaller limit) and try again."`
  - `HANG_SECONDS = 60` (upper bound of a hang fault).
  - Per-incident fault call counter lives on the incident (e.g. `incident.fault_calls`, created lazily), counted per attempt, starting at 1.

Behaviour per attempt: apply fault (`hang_on_calls` → wait `HANG_SECONDS` on a never-set `threading.Event`; `fail_on_calls` or `fail_always` → raise `TransientToolError(fault.get('error', 'Connection reset by peer'))`), then run the tool. If `settings.timeout` is set, run fault+tool in a **daemon** `threading.Thread` and `join(timeout)`; if still alive → `kind='failed'`, `timed_out=True`, `error=timeout_message(...)`, no retry. `ToolError` that is not `ToolUnavailable` → `kind='bad_call'`, its message. `TransientToolError` → record `str(exc)` in `retry_errors`, `sleep(backoff * 2**(retry-1))`, retry up to `max_retries`; when used up → `kind='failed'`, `error=f"{name} is unavailable after {attempts} attempts (last error: {last}). Continue with the other tools and say in the report what could not be checked."` Other `ToolUnavailable` → `kind='failed'`, its message, no retry. Any other exception → `kind='failed'`, `error=f"{name} failed with an internal error ({type(exc).__name__}: {msg}). Try a different query or another tool."` where `msg` is the exception text collapsed to one line and cut to 200 chars.

- [ ] **Step 1: Write the failing tests** (fake tools via `monkeypatch.setitem(tools.TOOLS, name, fn)`; `sleep` is a recorder list):
  - `test_ok_call_returns_result`: `kind == 'ok'`, `attempts == 1`, `result` is the tool's dict.
  - `test_transient_error_is_retried_with_backoff`: tool fails twice with `TransientToolError('503')` then succeeds → `kind == 'ok'`, `attempts == 3`, `retry_errors == ['503', '503']`, sleeps `[0.5, 1.0]`.
  - `test_retries_used_up_gives_final_message`: always fails → `kind == 'failed'`, `attempts == 3`, error starts with `'get_queue_status is unavailable after 3 attempts (last error: 503)'`.
  - `test_bad_call_is_not_retried`: tool raises `ToolError('limit must be a positive integer')` → `kind == 'bad_call'`, `attempts == 1`, sleeps `[]`.
  - `test_unknown_tool_is_a_bad_call`: name `'restart_service'` → `kind == 'bad_call'`.
  - `test_internal_error_is_one_short_line`: tool raises `KeyError('Traceback (most recent call last):\n' + 'x' * 500)` → `kind == 'failed'`, `'\n' not in error`, `'KeyError' in error`, the part inside the parentheses is ≤ 200 + len('KeyError: ') chars.
  - `test_timeout_is_not_retried`: `ToolSettings(timeout=0.05)`, tool sleeps 1 s → `kind == 'failed'`, `timed_out`, `attempts == 1`, `error == timeout_message('query_logs', 0.05)`, call returns in < 0.5 s.
  - `test_no_timeout_when_disabled`: `ToolSettings(timeout=None)`, tool sleeps 0.1 s → `kind == 'ok'`.
  - `test_faults_fail_on_calls`: incident with `faults={'get_service_status': {'fail_on_calls': [1, 2], 'error': '503 Service Unavailable'}}` → `attempts == 3`, `kind == 'ok'`.
  - `test_faults_fail_always`: `{'get_queue_status': {'fail_always': True}}` → `kind == 'failed'`, `'Connection reset by peer'` in error.
  - `test_faults_hang_times_out`: `{'query_logs': {'hang_on_calls': [1]}}`, `timeout=0.05` → first call `timed_out`; second `call_tool` → `kind == 'ok'`.
  - `test_fault_counters_are_per_incident`: two fresh `Incident` objects of the same folder with `fail_on_calls: [1]`, `max_retries=0` → both first calls `failed`.
  - `test_load_tool_settings`: `{}` → defaults; `{'TOOL_TIMEOUT_SECONDS': '3', 'TOOL_MAX_RETRIES': '0', 'TOOL_BACKOFF_SECONDS': '0.1'}` → those values.

- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q tests/test_harness.py` — Expected: FAIL (`ModuleNotFoundError: incident_agent.harness`).
- [ ] **Step 3: Implement** `incident_agent/harness.py` as specified above.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** — `git add incident_agent/harness.py tests/test_harness.py && git commit -m "Harness: tool timeout, retries with backoff, catch-all, fault injection"`

---

### Task 3: Raw loop uses the harness

**Files:**
- Modify: `incident_agent/loop.py` (`investigate`: the tool-call block; new `tool_settings` parameter)
- Modify: `incident_agent/runner.py` (pass `load_tool_settings()` to both loops)
- Test: `tests/test_loop.py`

**Interfaces:**
- Consumes: `call_tool`, `ToolSettings`, `load_tool_settings`, `ToolOutcome.trace_fields()` (Task 2).
- Produces: `loop.investigate(client, model, incident, report=None, max_steps=15, backend='', tool_settings: Optional[ToolSettings] = None)`; `None` → `load_tool_settings()`. Tool step detail gains `attempts`, `timed_out`, `retry_errors`; `ok` is `outcome.kind == 'ok'`. For `bad_call` and `failed` the model gets `{'error': outcome.error}` (same shape as today).

- [ ] **Step 1: Write the failing tests** in `tests/test_loop.py`:
  - `test_raw_loop_hang_does_not_block_the_run`: incident with `faults={'query_logs': {'hang_on_calls': [1]}}` (write `faults.json`), `tool_settings=ToolSettings(timeout=0.2)`, script: call `query_logs`, then call `query_logs` again, then report → whole `investigate` < 2.2 s; first tool step `timed_out is True`, `ok is False`; the tool message sent to the model contains `'timed out after 0.2 s'`; second tool step `ok is True`.
  - `test_raw_loop_tool_crash_reaches_the_model`: monkeypatch `get_service_status` to raise `KeyError('timestamp')` → run finishes with `stop_reason == 'answered'`; tool message contains `'internal error (KeyError'`.
  - `test_raw_loop_records_retries`: faults `fail_on_calls: [1, 2]` on `get_service_status`, `ToolSettings(backoff=0)` → tool step `attempts == 3`, `ok is True`.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q tests/test_loop.py` — Expected: the 3 new tests FAIL.
- [ ] **Step 3: Implement**: in `investigate`, parse arguments (keep the `JSONDecodeError` → `{'error': ...}` path), call `call_tool`, build the result from the outcome, add `outcome.trace_fields()` to the step detail. In `runner.run_investigation`, pass `tool_settings=load_tool_settings()` to the raw loop.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** — `git add incident_agent/loop.py incident_agent/runner.py tests/test_loop.py && git commit -m "Raw loop: tool calls through the harness (timeout, retries, catch-all)"`

---

### Task 4: PydanticAI loop uses the harness and `tool_timeout`

**Files:**
- Modify: `incident_agent/agent.py` (`_call`, `Tracer.wrap_tool_execute`, `_investigate`, `investigate`)
- Modify: `incident_agent/runner.py` (pass settings)
- Test: `tests/test_agent.py`

**Interfaces:**
- Consumes: Task 2 (`call_tool`, `ToolSettings`, `load_tool_settings`, `timeout_message`).
- Produces: `agent.investigate(config, incident, report=None, max_steps=15, model=None, tool_settings: Optional[ToolSettings] = None)`. `Agent(..., tool_timeout=settings.timeout)`; `_call` uses `call_tool(..., replace(settings, timeout=None))`. `bad_call` → `raise ModelRetry(outcome.error)` (as today). `failed` → return `{'error': outcome.error}` (a normal result: it must not use the per-tool retry budget). Tool steps carry `attempts`, `timed_out`, `retry_errors` (pass the outcome from `_call` to the Tracer keyed by `ctx.tool_call_id`; mechanism is the implementer's choice). A result that is exactly `{'error': ...}` makes the step `ok: false`.
- PydanticAI 2.78.0 raises `ModelRetry('Timed out after N seconds.')` on a timeout (`toolsets/function.py:941`); it reaches `wrap_tool_execute` wrapped (`ToolRetryError`, as noted in DECISIONS 12-04). The hook recognises `'Timed out after'`, sets `timed_out: true`, `ok: false`, and raises `ModelRetry(timeout_message(name, settings.timeout))` instead.

- [ ] **Step 1: Write the failing tests** in `tests/test_agent.py`:
  - `test_pydantic_timeout_gives_our_message`: faults `hang_on_calls: [1]` on `query_logs`, `ToolSettings(timeout=0.2)`; script: `query_logs`, `query_logs`, report → the retry prompt the model receives contains `'timed out after 0.2 s. Narrow the query'`; first tool step `timed_out is True`; `stop_reason == 'answered'`; run < 2.2 s.
  - `test_pydantic_tool_down_does_not_use_the_retry_budget`: faults `fail_always` on `get_queue_status`, `ToolSettings(backoff=0)`; script calls `get_queue_status` 4 times then reports → `stop_reason == 'answered'` (not `max_steps`); each tool step `ok is False`, `attempts == 3`; the tool return content contains `'is unavailable after 3 attempts'`.
  - `test_pydantic_tool_crash_reaches_the_model`: monkeypatch a tool to raise `KeyError('timestamp')` → `stop_reason == 'answered'`; tool return contains `'internal error (KeyError'`.
  - `test_faults_never_reach_the_model`: with a `faults.json` present, run a scripted investigation in **each** loop and assert no request sent to the model contains `'hang_on_calls'`, `'fail_on_calls'` or `'faults.json'`.
  - `test_pydantic_three_timeouts_force_the_report`: hang on calls `[1, 2, 3]`, `timeout=0.1`; script keeps calling `query_logs` → `stop_reason == 'max_steps'` (the known difference from the raw loop, spec §2).
- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q tests/test_agent.py` — Expected: the 4 new tests FAIL.
- [ ] **Step 3: Implement** as in Interfaces; `runner.run_investigation` passes `tool_settings=load_tool_settings()`.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** — `git add incident_agent/agent.py incident_agent/runner.py tests/test_agent.py && git commit -m "PydanticAI loop: tool_timeout with our message, harness retries, tool failures as results"`

---

### Task 5: The five failure fixtures

**Files:**
- Modify: `scripts/make_synthetic_fixtures.py` (new `failure_fixtures()`; call it last in `__main__`)
- Create (generated): `fixtures/incidents/fail-tool-hang/`, `fail-tool-flaky/`, `fail-tool-down/`, `fail-corrupt-logs/`, `fail-missing-file/`
- Modify: `tests/test_fixtures.py`

**Interfaces:**
- Produces: each failure folder = copy of its base folder's files, then: `expected.json` with `incident` renamed (and `"synthetic": true` kept), an empty `.failure` marker file, and the fault:

| Fixture | Base | Fault |
|---|---|---|
| `fail-tool-hang` | `bad-deploy` | `faults.json`: `{"query_logs": {"hang_on_calls": [1]}}` |
| `fail-tool-flaky` | `bad-deploy` | `faults.json`: `{"get_service_status": {"fail_on_calls": [1, 2], "error": "503 Service Unavailable"}}` |
| `fail-tool-down` | `redis-broker-oom` | `faults.json`: `{"get_queue_status": {"fail_always": true, "error": "Connection reset by peer"}}`; `expected.json` adds `"mentions_limitation": ["queue status", "could not", "unavailable", "not checked"]` |
| `fail-corrupt-logs` | `db-connection-drop` | 3 lines of `logs.jsonl` replaced: one with invalid JSON, one with `timestamp` removed, one cut in half. Pick fixed line numbers (deterministic) in the first 10% of the file, none of them containing any `key_evidence` string |
| `fail-missing-file` | `worker-hang` | `service.json` deleted |

- [ ] **Step 1: Write the failing tests** in `tests/test_fixtures.py`:
  - Change `SYNTHETIC` to exclude folders with a `.failure` file (they are copies; the base is already checked). `CASES` stays the 12 names.
  - `FAILURES = sorted(p for p in FIXTURES.iterdir() if (p / '.failure').exists())`; `test_there_are_failure_fixtures`: names == the 5 above.
  - `test_failure_fixture_matches_its_base` (parametrized): every file except `expected.json`, `faults.json`, `.failure`, and the broken file is byte-identical to the base; `expected.json` equals the base's except `incident` (and `mentions_limitation` for `fail-tool-down`).
  - `test_failure_fixture_evidence_is_readable` (parametrized): `Incident(folder)` loads; every `key_evidence` string appears in `json.dumps(incident.logs)` or the readable status/queue data.
  - `test_corrupt_logs_has_three_unreadable_lines`: `Incident(fail-corrupt-logs).unreadable_log_lines == 3`.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q tests/test_fixtures.py` — Expected: FAIL (folders missing).
- [ ] **Step 3: Implement** `failure_fixtures()` and run `.venv/bin/python scripts/make_synthetic_fixtures.py`.
- [ ] **Step 4: Verify** `git status --short fixtures/` shows only the 5 new folders (the 12 existing are unchanged), and `.venv/bin/python -m pytest -q` passes.
- [ ] **Step 5: Commit** — `git add scripts/make_synthetic_fixtures.py fixtures/incidents/fail-* tests/test_fixtures.py && git commit -m "Five failure fixtures (hang, flaky, down, corrupt logs, missing file)"`

---

### Task 6: Eval runner `--failures`, soft check, README

**Files:**
- Modify: `evals/run_evals.py` (`select_cases`, `main`, `grade`)
- Modify: `README.md` (how to run the failure fixtures; what they test)
- Test: `tests/test_grader.py`

**Interfaces:**
- Produces: `select_cases(names=None, failures=False) -> list`. Default: folders with `expected.json`, without `.private` and without `.failure`. `failures=True`: only `.failure` folders. Named cases always run. `--failures` flag; output folder `runs/evals-<time>-<backend>-<loop>-failures/`. `grade` adds `checks['mentions_limitation']` (True/False when the key exists, else None); it is **not** in the pass/fail list.

- [ ] **Step 1: Write the failing tests** in `tests/test_grader.py`:
  - `test_failure_fixtures_run_only_with_the_flag`: tmp fixtures `normal`, `broken` (with `.failure`), `real` (with `.private`) → `select_cases()` == `['normal']`; `select_cases(failures=True)` == `['broken']`; `select_cases(['broken'])` == `['broken']`.
  - `test_mentions_limitation_is_informational`: a passing report without the words → `checks['mentions_limitation'] is False` and `checks['passed'] is True`.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest -q tests/test_grader.py` — Expected: FAIL.
- [ ] **Step 3: Implement**; add a README section: the 5 fixtures, what each breaks, `.venv/bin/python evals/run_evals.py --failures`, and the three `TOOL_*` settings.
- [ ] **Step 4: Run** `.venv/bin/python -m pytest -q` and `.venv/bin/python -c "import sys; sys.path.insert(0, 'evals'); import run_evals; print(len(run_evals.select_cases()), len(run_evals.select_cases(failures=True)))"` — Expected: all pass; prints `12 5`.
- [ ] **Step 5: Commit** — `git add evals/run_evals.py tests/test_grader.py README.md && git commit -m "Evals: --failures runs the failure fixtures; mentions_limitation check"`

---

### Task 7: Real run and write-up (needs the user's OK: paid calls)

**Files:**
- Modify: `DECISIONS.md` (dated entry `## 2026-12-10: Tools fail gracefully (week 2, Tuesday)`)

- [ ] **Step 1: Ask the user** before running (≈ $1.50 on Gemini; SubAPI needs the gateway running).
- [ ] **Step 2: Run** `LLM_BACKEND=subapi .venv/bin/python evals/run_evals.py --failures` and `LLM_BACKEND=gemini .venv/bin/python evals/run_evals.py --failures`; then `.venv/bin/python scripts/failure_signals.py <both folders>`.
- [ ] **Step 3: Read every trace**: what error the model saw, what it did next, whether the report says what could not be checked. Also run the default 12 on one backend only if the user agrees (regression check).
- [ ] **Step 4: Write DECISIONS.md**: the choices (error kinds, timeout split, retry numbers, tolerant loader, fixtures kept out of the score) with reasons; the results table; the known PydanticAI/raw difference on repeated timeouts; what changed after reading the traces.
- [ ] **Step 5: Commit** — `git add DECISIONS.md && git commit -m "DECISIONS: Tuesday tool hardening and failure-fixture runs"`
