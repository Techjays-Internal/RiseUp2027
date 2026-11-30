# Thursday: PydanticAI rebuild, queue tool, 12 cases — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The agent runs on PydanticAI or the raw loop (picked by `AGENT_LOOP`), has a third tool `get_queue_status`, and is evaluated on 12 synthetic cases.

**Architecture:** `incident_agent/agent.py` is a PydanticAI version of `loop.investigate` that returns the same `Trace`. `incident_agent/runner.py` picks the loop from `AGENT_LOOP`; `run.py` and `evals/run_evals.py` call only the runner. `get_queue_status` reads a new `queue.json` per fixture, which the generator derives from that fixture's logs.

**Tech Stack:** Python 3.12, `pydantic-ai-slim[openai]==2.78.0`, OpenAI SDK, pytest.

**Spec:** `docs/superpowers/specs/2026-12-04-thursday-pydanticai-rebuild-design.md`

## Global Constraints
- `pydantic-ai-slim[openai]==2.78.0`, exact pin in `requirements.txt`.
- `AGENT_LOOP` values: `pydantic` (default) | `raw`; anything else raises `ConfigError`.
- SubAPI: `max_retries=0` (comes from `LLMConfig.max_retries`).
- Fixtures synthetic and deterministic (fixed seeds); `worker-hang-2026-11` never committed.
- No Gemini calls unless the user asks.
- Set `PYDANTIC_AI_NO_BANNER=1` before importing pydantic_ai (in `agent.py`).

## Review Focus
- A fixture without `queue.json` (e.g. the local real `worker-hang-2026-11`): `get_queue_status` returns a clear error, not a crash. Test in Task 3.
- `AGENT_LOOP` with stray case/whitespace (`" Pydantic "`): accepted. Test in Task 1.
- The PydanticAI loop hitting the step cap while the last reply asked for tools: the report is still forced and the trace says `max_steps`. Test in Task 2.
- An empty model reply under PydanticAI: not taken as the report. Test in Task 2.
- The eval runner called many times in one process (12 cases): no "Event loop is closed" noise and no shared client across loops. Checked in Task 5's real run.

---

### Task 1: `AGENT_LOOP` setting, `Trace.loop`, runner

**Files:**
- Modify: `incident_agent/llm.py` (add `LOOPS`, `load_agent_loop`)
- Modify: `incident_agent/loop.py` (`Trace.loop: str = 'raw'`)
- Create: `incident_agent/runner.py`
- Modify: `run.py`, `evals/run_evals.py` (call the runner; print/save `loop`)
- Test: `tests/test_llm_config.py`

**Interfaces:**
- Produces: `load_agent_loop(env=None) -> str`; `LOOPS = ('pydantic', 'raw')`;
  `run_investigation(config: LLMConfig, loop: str, incident: Incident, report: str | None = None, max_steps: int = 15) -> Trace`
  (raw: `loop.investigate(make_client(config), config.model, ...)`; pydantic: `agent.investigate(config, ...)`, imported lazily so the raw loop works without pydantic_ai installed).

- [ ] Write tests: `test_agent_loop_defaults_to_pydantic` (`load_agent_loop({}) == 'pydantic'`), `test_agent_loop_accepts_raw_ignoring_case_and_spaces` (`{'AGENT_LOOP': ' RAW '}` → `'raw'`), `test_unknown_agent_loop_is_rejected` (`'langgraph'` → `ConfigError`).
- [ ] Run `pytest tests/test_llm_config.py -q` → the 3 new tests fail.
- [ ] Implement; `run.py` header line shows `loop=<name>`; the eval summary meta gets `"loop"`; the eval run folder name ends `-<loop>`.
- [ ] Run the full `pytest -q` → all pass (raw-loop tests unchanged).
- [ ] Commit `Add AGENT_LOOP switch and a runner for both loops`.

### Task 2: PydanticAI loop with the raw loop's guards

**Files:**
- Create: `incident_agent/agent.py`
- Modify: `requirements.txt` (add the pin)
- Test: `tests/test_agent.py`

**Interfaces:**
- Consumes: `SYSTEM_PROMPT`, `FINALISE_PROMPT`, `EMPTY_REPLY_PROMPT`, `KEEP_FULL_ROUNDS`, `OLD_RESULT_CHARS`, `MAX_TOOL_RESULT_CHARS`, `Trace`, `Step` from `loop.py`; `TOOLS`/tool functions, `ToolError` from `tools.py`.
- Produces: `investigate(config: LLMConfig, incident: Incident, report: str | None = None, max_steps: int = 15, model=None) -> Trace`
  (`model` overrides the real model; tests pass a `pydantic_ai.models.function.FunctionModel`). It uses `agent.run_sync`, so there's no `asyncio.run` per call. The trace has the same `Step` shapes as the raw loop (`kind`, `latency_ms`, `detail` with tokens/tool_calls/name/arguments/ok/result_chars/total_matches), and `trace.loop = 'pydantic'`.
- Tools are registered from one function per tool that calls `run_tool(ctx.deps, name, kwargs)`, so `get_queue_status` (Task 3) only needs adding to `tools.py` plus one wrapper here. A `ToolError` raises `ModelRetry`.
- Guards:
  - step cap: `UsageLimits(request_limit=max_steps)`, then on `UsageLimitExceeded` a second run with `message_history` and `model_settings={'tool_choice': 'none'}`, with `stop_reason='max_steps'`;
  - shorten old results: a `ProcessHistory` processor that cuts `ToolReturnPart` content older than `KEEP_FULL_ROUNDS` model responses to `OLD_RESULT_CHARS`, with the same suffix text as the raw loop;
  - empty reply: an `after_model_request` hook raises `ModelRetry(EMPTY_REPLY_PROMPT)` when the response has no text and no tool calls, counted in `trace.empty_replies`, with output retries capped at `MAX_EMPTY_REPLIES`; after that the report is forced;
  - `request_chars`: summed in the model-request hook from the messages sent.

- [ ] Write tests with `FunctionModel`, each using the `incident` fixture style of `tests/test_loop.py`:
  `test_pydantic_loop_runs_tools_then_returns_report` (tool step present, `stop_reason=='answered'`, `loop=='pydantic'`),
  `test_pydantic_tool_error_goes_back_to_the_model` (bad `kind` → the next request contains the error text),
  `test_pydantic_max_steps_forces_report_even_mid_tool_call` (the model always calls a tool; `max_steps=2` → `stop_reason=='max_steps'`, report text present),
  `test_pydantic_empty_reply_is_not_the_report` (first reply empty, second text → report is the second, `empty_replies==1`),
  `test_pydantic_old_tool_results_are_shortened` (monkeypatch `OLD_RESULT_CHARS=50`; by round 4 the first result sent is ≤ 50 chars + suffix).
- [ ] Run `pytest tests/test_agent.py -q` → fail (module missing).
- [ ] `pip install` the pin into `.venv`; implement.
- [ ] Run `pytest -q` → all pass.
- [ ] Commit `Rebuild the agent loop on PydanticAI behind AGENT_LOOP`.

### Task 3: `get_queue_status` tool and `queue.json`

**Files:**
- Modify: `incident_agent/tools.py` (tool, schema, `Incident.queue`), `incident_agent/agent.py` (register it), `incident_agent/loop.py` (prompt names three tools)
- Modify: `scripts/make_synthetic_fixtures.py` (`queue_snapshot(log, as_of, worker_alive_until=None, broker_reachable=True, extra_waiting=None) -> dict`; `write_fixture` writes `queue.json`)
- Modify: `fixtures/incidents/*/` (regenerated, 5 existing)
- Test: `tests/test_loop.py`, `tests/test_fixtures.py`

**Interfaces:**
- Produces: `get_queue_status(incident) -> dict` returning `incident.queue`; it raises `ToolError('This incident has no queue snapshot (queue.json)')` when the file is missing. `Incident.queue` is `None` when the file is absent.
- `queue.json` shape:
  `{"as_of", "broker": {"url", "reachable", "error"?}, "workers": [{"name", "responding", "last_heartbeat"}], "queues": [{"name": "celery", "waiting", "waiting_by_task": {task: n}}], "tasks": {task: {"last_succeeded", "last_failed"}}}`.
- `tasks[*].last_succeeded` / `last_failed` = the timestamp of the last `succeeded` / `raised unexpected` log line for that task (computed from `log.entries`). `waiting` = beat sends since the worker stopped (0 if alive) plus `extra_waiting`; worker-hang adds `interviews.tasks.process_transcript_and_assess: 3`.

- [ ] Write tests:
  `test_queue_status_returns_snapshot` and `test_queue_status_without_snapshot_is_a_tool_error` in `test_loop.py`;
  in `test_fixtures.py`, `test_queue_snapshot_matches_logs[folder]` (for each task, `last_succeeded` equals the last succeeded line's timestamp to the second, `last_failed` likewise, and `waiting == 0` iff some worker is responding).
- [ ] Run → fail.
- [ ] Implement; regenerate the fixtures (`scripts/make_synthetic_fixtures.py`). `git diff --stat fixtures` should show only new `queue.json` files plus unchanged logs.
- [ ] Run `pytest -q` → all pass.
- [ ] Commit `Add get_queue_status tool and queue snapshots`.

### Task 4: Seven new synthetic cases

**Files:**
- Modify: `scripts/make_synthetic_fixtures.py` (7 builders, added to `__main__`)
- Create: `fixtures/incidents/{worker-hang-resume-scoring,bad-deploy-candidates-api,missing-org-subscription,healthy-emails-delayed,ai-provider-outage,email-provider-auth,redis-broker-oom}/`
- Modify: `tests/test_fixtures.py` (only if a new case needs an exception to an existing check, stated in the test)

**Interfaces:**
- Consumes: `Log`, `write_fixture`, `queue_snapshot`, `service_block`, `build`.
- Each case: a distinct seed, at least one distractor, and an `expected.json` with the existing fields (`root_cause_any_of`, `started_at`, `key_evidence`, `ruled_out`, `distractors`, `fix_needs_approval`, and `no_incident` for the healthy variant).
- Facts per case (from the spec):
  - **worker-hang-resume-scoring:** broker lost on a different date. Report: "resume scores not updating since Monday".
  - **bad-deploy-candidates-api:** deploy → `/jobs/api/candidates/` 500 `KeyError`.
  - **missing-org-subscription:** one org's users get 500 on the billing page (missing subscription record).
  - **healthy-emails-delayed:** queue empty, emails succeeding, `no_incident`.
  - **ai-provider-outage:** `api.openai.com` 503 window → save-assessment 502; worker fine.
  - **email-provider-auth:** `process_pending_emails` raises 401 after a key revocation (platform event).
  - **redis-broker-oom:** beat `OOM command not allowed when used memory > 'maxmemory'`; broker `reachable: true` with `error`; the worker is responding but idle.

- [ ] Implement the builders; regenerate.
- [ ] Run `pytest -q` → all fixture checks pass for 12 cases (the `test_answer_key_evidence_exists_in_the_data` check proves each answer is findable).
- [ ] Commit `Add seven synthetic eval cases (12 total)`.

### Task 5: Eval runs, README, DECISIONS

**Files:**
- Modify: `README.md`, `DECISIONS.md`, `.env.example` (add `AGENT_LOOP=pydantic`)

- [ ] Run `AGENT_LOOP=pydantic LLM_BACKEND=subapi .venv/bin/python evals/run_evals.py <12 synthetic cases>`, then the same with `AGENT_LOOP=raw`.
- [ ] Read every failing report and classify each failure as agent, grader or SubAPI.
- [ ] README: setup (`AGENT_LOOP`, the pin), three tools, how to run the agent and the evals, the case list.
- [ ] DECISIONS: a dated entry with results per loop, the failure classification and what's next.
- [ ] Run `pytest -q` → pass; commit `Run evals on both loops; document Thursday`.
