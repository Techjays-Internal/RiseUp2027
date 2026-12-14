# Tuesday plan: harden the tools (Dec 9)

Branch: `week2-harness`. Working file, untracked, do not commit.

Goal: no tool input, tool failure or model-API failure can crash a run, silently return wrong data, or hang it. Every failure reaches the model as `{error, hint}` or is recorded as a clean stop reason.

## Audit: what exists, what breaks (probed against `demo/sample_logs.parquet`)

| Plan item | Exists | Gap found by probing |
|---|---|---|
| Validate every tool input | Pydantic models, `limit`/`top_n` bounds, `_bounds()` for time | **G1** Unknown argument names are silently dropped. `query_logs {"path": "union"}` ignores the filter and returns all 519 rows with no error. This is the worst one: the model gets wrong data and believes it. **G2** Arguments that are valid JSON but not an object (`'[1,2]'`) raise an uncaught `TypeError` in `ToolBox.call`. **G3** Naive timestamps (`2020-07-16T14:10:00`, no Z) give `tool failed: TypeError` with no usable hint. **G4** `start`/`end` outside the investigation window are accepted, so a tool can read outside the window (`log_stats start=2020-07-01` works). **G5** `ip`, `status`, `method` accept junk (`"not an ip"`, `99999`) and return 0 rows with no hint. `request_ids` items are unchecked. `offset` has no upper bound. |
| Read-only DuckDB | Tools take structured filters only, all values bound as parameters, no free SQL | **G6** The connection is an ordinary writable in-memory connection with config unlocked. Nothing enforces read-only if a future tool or a bug passes SQL. |
| Timeouts | Raw loop: `timeout=90` on the model call. | **G7** No timeout on any tool call (a slow DuckDB query blocks the run). **G8** Pydantic AI: no explicit model timeout. |
| Retries with backoff | Raw loop: LiteLLM `num_retries=2`. Pydantic AI: one whole-run retry on `ModelConnectionError`. | **G9** Pydantic AI has no retry or backoff on rate limit (429) or 5xx. This is what produced the fake "unclear" reports on Monday. The whole-run retry also resets the step count, so it can double the budget. |
| Actionable errors | `{error, hint}` on unknown tool, bad JSON, invalid arg | **G10** Generic `tool failed: <ExceptionName>` hides the cause. Empty results (`total_matches: 0`) carry no hint on what to try next. **G11** Rows with an unreadable timestamp are excluded by every query and never reported in tool output (`log_stats.malformed_rows` counts only null path/method/ip). |
| Hand tests | `test_tools.py` covers bad arguments, empty and malformed windows, limit cap, parallel safety | Missing: killed tool, slow tool, API errors, G1 to G5, G11. |

## Build order (tests first for each)

1. **Input validation** (`agent/tools.py`)
   - `model_config = ConfigDict(extra="forbid")` on all four argument models. The error names the unknown field and lists the valid ones (fixes G1).
   - In `call()`: reject non-object arguments with `{error: "arguments must be a JSON object", hint: schema field names}` (G2). Put the whole `model(**args)` call inside the validation try.
   - `_bounds`: treat naive timestamps as UTC (G3), clamp or reject outside the window. Decision: **reject** with an error that states the window (`{error: "start is before the investigation window (...)", hint: "use a time inside <p0>..<p1>"}`) so the model learns the window rather than being silently clamped (G4).
   - Field checks: `ip` validated with `ipaddress`; `status` 100 to 599; `method` letters only, max 10; `request_ids` items max 64 chars; `offset` max 100000; `path_contains` max 200 (G5).
   - Empty result hint: when `total_matches == 0` add `hint` ("no rows match; loosen filters or check log_stats for valid IPs and paths"). Same for `match_signatures` with `scanned == 0`.
2. **Read-only store** (`agent/store.py`)
   - After building the view: `SET enable_external_access=false` is not possible (view reads the file lazily), so the decision is: keep the view, then `SET lock_configuration=true` so settings cannot be changed, and make `rows()`/`columns()` refuse any statement that does not start with `SELECT` or `WITH` (G6).
   - Test: a `DROP`/`COPY`/`INSTALL` string sent through `store.rows` raises a clear error and the view still works.
   - Record in DECISIONS: DuckDB in-memory has no true read-only mode; this is defence in depth and the real guard is that tools never accept SQL.
3. **Tool timeout** (`agent/store.py`, `agent/tools.py`)
   - `store.rows()` starts a `threading.Timer(TOOL_TIMEOUT_S=10)` that calls `con.interrupt()`; catch `duckdb.InterruptException` and raise `ToolTimeout`. `ToolBox.call` turns it into `{error: "query timed out after 10s", hint: "narrow the time range or add an ip filter"}` (G7).
   - Also wrap the Python-side work in `_match` (signature scan loops over all rows): check elapsed time per row batch and stop with a partial note instead of hanging.
   - Test with a fake slow store (sleep inside `rows`) so no real slow query is needed.
4. **Model-call retries and timeout** (`agent/pai_engine.py`, new `agent/retry.py`)
   - One helper `with_backoff(fn, attempts=4, base=2s, cap=30s, jitter)` that retries on rate limit (HTTP 429), 5xx and connection errors, honours `Retry-After` when the exception carries it, and logs a `retry` trace event with attempt, wait and error class each time (G9).
   - Apply it per model request inside the existing `model_request` hook (not around the whole run), so a retry never resets steps or double-spends the step budget.
   - Set `model_settings["timeout"] = 60` for Pydantic AI (G8). Keep LiteLLM `num_retries=2, timeout=90` for the raw loop, but log retries is not possible there; record that in DECISIONS rather than reimplementing.
   - Failure after the last attempt: `stop_reason="model_error"` as today, `no_report` already fails the case in evals.
   - Tests with a fake model that raises 429 twice then succeeds (expect success plus two `retry` events), and one that always raises (expect `model_error`, bounded wait via a patched sleep).
5. **Better errors and malformed rows** (`agent/tools.py`)
   - Replace `tool failed: <Name>` with the exception class plus a short message (no stack, no paths) and a hint (G10).
   - `log_stats`: add `unreadable_timestamps` count for the whole file view (G11) and mention it in a `note` when non-zero.
6. **Hand tests** (`tests/test_hardening.py`, no API key): killed tool (a tool function that raises mid-run; the run still ends with a report and a tool_call error event on both engines via the fake model), slow tool (timeout), empty result (hint present), malformed rows (null ts, null path), G1 to G5 as one table-driven test, non-object arguments, read-only refusals.

## Definition of done

- `pytest -q` and `ruff check --select E9,F,B --ignore B008 agent evals tests` clean.
- Golden set on the fake model: no tags, 13/13.
- One real-model serial run of the golden set on each engine (haiku): no regression against Monday's 39/39 per engine. Expect the validation changes to be invisible to correct calls; any new `bad_arguments` tag is a prompt or schema problem to look at, not to hide.
- DECISIONS.md: dated Tuesday rows (extra="forbid", reject out-of-window times, read-only is defence in depth, backoff per model request, Pydantic AI vs LiteLLM retry difference).
- Status section appended here.

## Risks

- `extra="forbid"` will turn previously silent typos into errors. If the model repeatedly sends a plausible alias (for example `path`), add it as a documented field instead of weakening validation. Watch the `bad_arguments` tag on the real run.
- Rejecting out-of-window times could confuse the model near window edges. The error text states the window, which is the mitigation; check traces from the real run.
- `con.interrupt()` can race with a query that just finished. Guard with a flag and cancel the timer in `finally`.
- Statement-prefix check on `rows()` is a guard rail, not a sandbox. Do not describe it as one.

## Status at end of Tuesday

Done, all of G1 to G11. Change from plan: step 4 uses Pydantic AI's built-in `RetryOnModelErrors` instead of a custom `agent/retry.py` (a hook may not call its handler twice). 160 tests pass, lint clean, real-model golden set 13/13 on both engines, tags none. Not done: retries in the raw loop are LiteLLM's and untraced.
