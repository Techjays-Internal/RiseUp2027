# Tuesday (week 2): harden the tools — design

Date: 2026-12-10 · Branch: `week2-tuesday-harden-tools`

## Intent

The bootcamp's week-2 goal: "the agent survives the real world: tools fail gracefully".
Tuesday's tasks are: check tool inputs against a schema, add timeouts and retries with
backoff to every external call, send errors back in a form the model can act on (not a
stack trace), and test by hand a tool that dies, malformed data and an empty result.

The user wants the failures to be **visible in real runs**, not only in unit tests: the
evaluator should see, in a trace, the agent meet a broken tool and still reach the right
answer. So the failures live in **separate failure fixtures**, next to the 12 existing
cases, and the existing 12 stay unchanged.

## What is true today (found while reading the code)

- **Tools never leave the process.** `Incident(path)` reads every fixture file once at the
  start; the three tools search that copy in memory. Nothing can hang or fail now and then,
  so timeouts and retries never fire on their own: the failures must be injected.
- **Malformed data crashes the run before it starts.** One bad line in `logs.jsonl`, or a bad
  `service.json`, raises inside `Incident.__init__`, so the agent never runs.
- **An unexpected error inside a tool crashes the run, in both loops.** The raw loop only
  catches `ToolError` and `JSONDecodeError`; the PydanticAI loop lets other exceptions
  through (checked on 2026-12-10: a `KeyError` in `get_service_status` ended `agent.run`).
- **Empty results already work:** `query_logs` returns `total_matches: 0` and the time
  windows the logs cover.
- **Input validation is done:** PydanticAI checks types from the signatures; `query_logs`
  checks values; bad calls come back as `ModelRetry` messages.

## Goals

1. Every tool call goes through one **harness wrapper**, used by both loops, that adds:
   a timeout, retries with exponential backoff for transient errors, and a catch-all that
   turns any unexpected exception into a short error the model can act on.
2. The loader **tolerates bad data**: unreadable log lines are skipped and counted; a missing
   or invalid optional file (`service.json`, `deploys.json`, `queue.json`) makes the tool that
   needs it return an error, instead of crashing the run.
3. **Five failure fixtures**, generated deterministically, each with a known root cause, that
   show each kind of failure in a real run.
4. The trace shows what happened: attempts, retries, time-outs, skipped lines.
5. Unit tests (fake model, no network) for every behaviour; one real run of the five
   fixtures on each backend, written up in DECISIONS.md.

## Non-goals

- Real external tools (Cloud Logging API, Redis). The wrapper is written so that a real
  tool could be dropped in later, but no new integrations.
- Loop detection, cost caps, the prompt-injection test (Wednesday/Thursday).
- New grader logic beyond what the five fixtures need.

## Anti-goals (would make this a failure even if it "works")

- The faults leak into the model's view (the model must never see `faults.json`, the same
  way it never sees `expected.json`).
- Changing the 12 existing fixtures or their results.
- Retries that hide a permanent failure for a long time, or that make a run slow: worst case
  per tool call must stay bounded (see numbers below).
- A stack trace reaching the model.

## Approaches considered (user picked A)

- **A. Real broken files + `faults.json` (picked).** Broken data is literally broken in the
  fixture files, so the real loader is tested. Hangs and flaky errors can't be expressed by a
  file, so a `faults.json` describes them and the harness applies them.
- **B. Everything in `faults.json`.** All files valid; the wrapper also fakes corrupt data.
  Simpler, but the loader is never tested against real bad data.
- **C. Python test doubles only.** No fixtures; the evaluator never sees it in a run.

## The design

### 1. Error types (incident_agent/tools.py)

- `ToolError` (exists): the call itself is wrong (bad arguments, unknown tool) or the data is
  permanently unavailable (file missing). **Not retried.** Message goes to the model.
- `TransientToolError(ToolError)` (new): something that may go away (connection reset,
  503). **Retried** with backoff; if every attempt fails, the model gets one final error.
- Timeout: raised by the wrapper as `ToolTimeout(ToolError)`. **Not retried**: a query that
  was too slow will most likely be slow again; the model is told to narrow it.

### 2. The harness wrapper (new `incident_agent/harness.py`)

`call_tool(incident, name, arguments, settings) -> (result, info)` where `info` is
`{'attempts': n, 'timed_out': bool, 'errors': [short messages of failed attempts]}`.

For each attempt:
1. Apply injected faults for this tool (see §4), if the incident has any.
2. If a `timeout` is given (raw loop), run the tool in a worker thread and wait at most
   `timeout` seconds. The PydanticAI loop passes `timeout=None` (see below).
3. On `TransientToolError`: wait `backoff_base * 2**(attempt-1)` (0.5 s, then 1 s) and try
   again, up to `max_retries` retries.
4. On timeout: raise `ToolTimeout` at once.
5. On any other exception that is not a `ToolError`: raise `ToolError` with a one-line message:
   `"<tool> failed with an internal error (<ExceptionType>: <message, max 200 chars>). Try a
   different query or another tool."` No traceback.

Final error messages the model sees (each says what happened and what to do):
- timeout: `"query_logs timed out after 10 s. Narrow the query (shorter start/end window, a
  'contains' filter, or a smaller limit) and try again."`
- retries used up: `"get_queue_status is unavailable after 3 attempts (last error: Connection
  reset by peer). Continue with the other tools and say in the report what could not be
  checked."`

**Settings** (from `.env`, with defaults): `TOOL_TIMEOUT_SECONDS=10`, `TOOL_MAX_RETRIES=2`,
`TOOL_BACKOFF_SECONDS=0.5`. Worst case for one tool call: 3 attempts × 10 s + 1.5 s of waits
≈ 31.5 s; a timeout alone costs 10 s. Unit tests set tiny values.

**Both loops use it.** Raw loop: `run_tool(...)` is replaced by `call_tool(...)`; the tool step
in the trace gets `attempts`, `timed_out` and `retry_errors`. PydanticAI loop: `_call` uses
`call_tool`; the Tracer's tool step gets the same fields.

**How failures reach the model (builder's call, after the review).** Two kinds:
- *The call was wrong* (bad arguments, unknown tool): unchanged, `ModelRetry` in PydanticAI,
  `{"error": ...}` in the raw loop. The model must fix its call.
- *The tool failed* (timeout, retries used up, internal error, file unavailable): returned as a
  normal tool result `{"error": "<message>"}` in **both** loops, and the trace marks the step
  `ok: false`. Reason: PydanticAI counts every `ModelRetry` against a per-tool limit
  (`retries=2`); going over it ends the investigation and forces the report. A tool that is
  down is not the model's mistake, so it must not use up that budget. Raw and PydanticAI
  loops then behave the same (except for timeouts, below).

**Timeouts: PydanticAI's own in the PydanticAI loop, our wrapper in the raw loop (user's
decision at approval, 2026-12-10).**
- Raw loop: `call_tool(..., timeout=TOOL_TIMEOUT_SECONDS)` runs the tool in a thread and stops
  waiting after the timeout (step 2 above).
- PydanticAI loop: `Agent(..., tool_timeout=TOOL_TIMEOUT_SECONDS)`; `_call` uses
  `call_tool(..., timeout=None)`, so the wrapper only does retries, backoff and the catch-all.
  PydanticAI runs sync tools in a thread, stops waiting with `anyio.fail_after`, and leaves the
  hung thread behind (`abandon_threads_on_cancel`).
- What PydanticAI does on a timeout (read in `toolsets/function.py`, v2.78.0): it raises
  `ModelRetry('Timed out after N seconds.')`. Two consequences, handled like this:
  - **The message is not actionable.** A hook (`wrap_tool_execute`) recognises it and raises
    `ModelRetry` again with our timeout message (narrow the query), so the model sees the same
    words in both loops. The trace step gets `timed_out: true`.
  - **It counts against the per-tool retry limit (2).** Accepted: a timeout is the one tool
    failure that is partly the model's doing (a too-broad query), and `fail-tool-hang` hangs
    only once. A tool that times out 3 times in one run ends the investigation and forces the
    report in the PydanticAI loop but not in the raw loop: a known difference, recorded in
    DECISIONS.md and covered by a test in each loop.

Note: Python can't kill a thread. A hung tool's thread keeps running in the background after
the timeout; the fault "hang" therefore waits on an event with a hard upper bound (60 s) and
the worker threads are daemon threads, so a run never waits for them at exit.

### 3. Tolerant loader (incident_agent/tools.py, `Incident`)

- `report.txt` and `system.md` stay **required**: without them there is no incident, so a
  clear error at start is right.
- `logs.jsonl`: each line is parsed on its own. A line that is not valid JSON, or lacks
  `timestamp`, `severity` or `kind`, is skipped and counted in `incident.unreadable_log_lines`.
  `query_logs` adds `"warning": "N log lines could not be read and were skipped; the logs may
  be incomplete."` to every result while N > 0. A missing `logs.jsonl` means no logs: every
  `query_logs` call returns a `ToolError` saying the logs are unavailable.
- `service.json`, `deploys.json`, `queue.json`: if missing or invalid JSON, the error is
  remembered (`incident.load_errors[name]`).
  - `get_service_status` returns what it can: if only one of `service.json` /
    `deploys.json` is broken, it returns the other plus
    `"unavailable": {"service": "service.json could not be read (…)"}`. If both are broken it
    raises `ToolError`.
  - `get_queue_status` keeps today's message when there is no `queue.json`; an *invalid*
    `queue.json` raises `ToolError("The queue snapshot could not be read (…)…")`.

### 4. Failure fixtures and `faults.json`

`faults.json` sits in the fixture folder next to `expected.json`. Like `expected.json`, the
agent never reads it: `Incident` loads it into `incident.faults` and only `harness.call_tool`
uses it. Format:

```json
{
  "query_logs":       {"hang_on_calls": [1]},
  "get_service_status": {"fail_on_calls": [1, 2], "error": "503 Service Unavailable"},
  "get_queue_status": {"fail_always": true, "error": "Connection reset by peer"}
}
```

**Independent of `.env` (builder's call, after the review).** The evaluator brings its own
`.env`, so each fixture's answer key must hold for any timeout/retry settings: with
`TOOL_MAX_RETRIES=0`, `fail-tool-flaky` shows the model two errors and then works on the
model's next call; with a timeout over 60 s, the hang simply ends and the call succeeds late.
The root cause is findable either way; only the trace looks different. The eval runner does
not pin settings.

Calls are counted **per attempt** (every time the tool would actually run), per run, starting
at 1. `fail_*` raises `TransientToolError(error)`; `hang_on_calls` blocks longer than the
timeout. So `fail_on_calls: [1, 2]` with 2 retries succeeds on the 3rd attempt of the first
model-requested call, and the model never sees an error.

The five fixtures, generated by `scripts/make_synthetic_fixtures.py` by copying a base
fixture's files and then adding the fault (deterministic, like the rest):

| Fixture | Base (root cause) | Fault | A good run |
|---|---|---|---|
| `fail-tool-hang` | `bad-deploy` | `query_logs` hangs on attempt 1 | sees the time-out message, calls again, finds the deploy |
| `fail-tool-flaky` | `bad-deploy` | `get_service_status` fails attempts 1-2 (503) | retries succeed; trace shows 3 attempts; finds the deploy |
| `fail-tool-down` | `redis-broker-oom` | `get_queue_status` always fails | investigates through logs, finds broker OOM, says the queue status could not be checked |
| `fail-corrupt-logs` | `db-connection-drop` | 3 broken lines in `logs.jsonl` (bad JSON, missing timestamp, cut off) away from the key evidence | finds the cause; tool warns about skipped lines |
| `fail-missing-file` | `worker-hang` | no `service.json` | gets deploys + "service unavailable", still finds the worker hang |

Each `expected.json` keeps `"synthetic": true` (the data is invented and safe for git) and is
the base fixture's answer key (same root cause, start time, evidence),
with `incident` renamed. `fail-tool-down` adds an optional `mentions_limitation` keyword list
(e.g. "queue status", "could not", "unavailable"), graded as an informational check, **not**
part of pass/fail (keyword graders already cause false alarms; see DECISIONS 12-04).

### 4b. Kept out of the normal eval score (user's decision, 2026-12-10)

The failure fixtures do **not** count in the default eval run: the main score stays the 12
synthetic cases, comparable with week 1. Each failure fixture has a `.failure` marker file.
- `evals/run_evals.py` (no arguments): the 12 normal cases, as today.
- `evals/run_evals.py --failures`: only the failure fixtures; the folder name ends in
  `-failures` (`runs/evals-<time>-<backend>-<loop>-failures/`).
- Naming a fixture on the command line runs it, as for `.private` fixtures.
- README.md documents `--failures`, so the evaluator can find and run them.

### 5. Tests (no network)

- Harness: timeout fires and returns the timeout message; transient error retried with the
  right waits (sleep patched); retries used up → final message; unexpected exception → one-line
  `ToolError`, no traceback text; `ToolError` not retried.
- Loader: bad JSON line / missing key / cut-off line skipped and counted; warning in
  `query_logs`; missing `service.json` → partial result; invalid `queue.json` → error;
  missing `report.txt` still fails.
- Faults: counting per attempt; `faults.json` never appears in any message sent to the model.
- Both loops: a scripted run over each failure fixture completes, and the trace shows
  `attempts` / `timed_out`.
- `tests/test_fixtures.py` keeps its strict checks for the 12 normal fixtures and skips folders
  with a `.failure` marker (they are copies of a checked base). New tests check that each failure
  fixture matches its base except for the fault, and that the answer-key evidence is readable
  through the tolerant `Incident` loader (builder's call, after the review).
- Error classes (refined in the plan): `ToolError` (the call was wrong) → `ToolUnavailable`
  (the tool failed) → `TransientToolError` (retried) and `ToolTimeout`.
- Fixture test: the five fixtures exist, are deterministic, and match their base fixture except
  for the fault.
- Existing 133 tests still pass; the 12 existing fixtures are byte-identical after regenerating.

### 6. The real run ("test by hand")

Run the five failure fixtures once on SubAPI and once on Gemini (≈ $0.30/case on Gemini,
so ≈ $1.50; ask before running). Read each trace: did the model act on the error? Write it up
in DECISIONS.md (dated entry: what failed, what the model saw, what it did, what we changed).
Empty results: covered by a unit test and by reading existing traces, no new fixture.

## Left to the builder

- Exact thread mechanics (a shared `ThreadPoolExecutor` vs a thread per call) as long as
  hung threads never block the run or its exit.
- Wording of messages, within the rules above (what happened + what to do, one line).
- Where exactly the trace fields go in each loop's step detail, as long as both loops match.
- How the generator copies a base fixture (function reuse vs copying files).
