# M01 — Capture SDK (`telltale-sdk`)

- **Purpose:** The Telltale *module* that runs inside the target process: one `init()` call auto-instruments known SDKs, one decorator covers custom code, and every span gets a session ID, an endpoint ID and redaction before export. Must fail open.
- **Depends on:** M00
- **Provides:** `telltale.init()`, `@telltale.capture`, `telltale.session()`, span processors, OTLP export.
- **Owns folders:** `sdk/`
- **Design refs:** LLD "Module SDK", "Span schema"; Technical doc "Module behaviour".

---

## Tasks

### - [x] M01-T01 — `init()` and tracer setup
**Subtasks**
- [x] `telltale.init(service, session_from=None, manifest="telltale.yaml", endpoint=None)`; reads env vars from LLD "Configuration"
- [x] Returns immediately (no-op) if `TELLTALE_ENABLED=false`
- [x] Tracer provider + OTLP HTTP exporter + batch span processor with bounded queue (default 2,048) that drops when full and counts drops
- [x] Idempotent: second call is a no-op with a debug log
- [x] Any exception inside `init()` is caught, logged once, and leaves the process untouched

**Test cases**
- [x] M01-T01-G1 After `init()`, a manual span reaches an in-memory exporter with `service.name` set
- [x] M01-T01-G2 Calling `init()` twice creates one provider only
- [x] M01-T01-G3 Env var `OTEL_EXPORTER_OTLP_ENDPOINT` is respected
- [x] M01-T01-B1 `TELLTALE_ENABLED=false` → no provider installed, no spans exported
- [x] M01-T01-B2 Unreachable collector → agent code continues; no exception raised; dropped-span counter increases
- [x] M01-T01-B3 Corrupt `telltale.yaml` → `init()` logs one error, SDK disabled, host continues
- [x] M01-T01-B4 Queue full (10,000 spans burst) → host never blocks more than 1 ms per span (timed)

---

### - [x] M01-T02 — Auto-instrumentation of provider SDKs and frameworks (L1, L2)
**Subtasks**
- [x] Detector: which of `openai`, `anthropic`, `litellm`, `langchain`/`langgraph`, `google.genai`, `boto3` (Bedrock), `mistralai`, `cohere`, `ollama` are importable
- [x] Enable matching OpenInference or OpenLLMetry instrumentors; record which one in `telltale.capture.layer`
- [x] Normaliser hook that maps instrumentor-specific attributes onto `core.schema` names (shared mapping table with M03)
- [x] Capture streaming responses fully (token counts from the final chunk) without breaking the stream for the caller
- [x] Optional extras in `pyproject.toml` per instrumentor so installs stay small

**Test cases**
- [x] M01-T02-G1 OpenAI SDK call against a local mock server → `llm_call` span with model, input and output tokens
- [x] M01-T02-G2 Anthropic SDK call (mock) → same, including cache read/write tokens
- [x] M01-T02-G3 LangGraph two-node graph with a tool → nested spans: agent → llm_call → tool_call
- [x] M01-T02-G4 Streaming call: caller receives every chunk unchanged; span has final token counts
- [x] M01-T02-B1 SDK installed but instrumentor missing → warning logged, other instrumentors still active
- [x] M01-T02-B2 Provider returns HTTP 500 → span status error, exception propagates to caller unchanged
- [x] M01-T02-B3 Unsupported library version → instrumentor skipped with a warning, no crash

---

### - [x] M01-T03 — `@telltale.capture` decorator (L3)
**Subtasks**
- [x] Decorator for sync, async, generator and async-generator functions; `endpoint`, `kind`, `parse` arguments
- [x] Records arguments (by name), return value, exception, latency into redacted span attributes
- [x] `parse=` loads a mapping (from `telltale.yaml` or a registered function) that extracts model, tokens and messages from unknown response objects
- [x] Context manager `telltale.span(name, endpoint, kind)` for manual spans
- [x] Preserves function signature, docstring and `__wrapped__`

**Test cases**
- [x] M01-T03-G1 Sync tool function → `tool_call` span with args and result
- [x] M01-T03-G2 Async function → span duration covers the awaited work
- [x] M01-T03-G3 Generator → span closes when the generator is exhausted
- [x] M01-T03-G4 `parse="custom_client"` extracts tokens from a custom response dict
- [x] M01-T03-B1 Wrapped function raises `ValueError` → same exception, same traceback reaches caller; span marked error
- [x] M01-T03-B2 Bug inside the parse mapping → span recorded without tokens, host function result unchanged
- [x] M01-T03-B3 Non-serialisable argument (socket object) → recorded as `<repr>`, no crash
- [x] M01-T03-B4 Decorator on a function when SDK disabled → zero overhead path (no span created)

---

### - [x] M01-T04 — Session resolver
**Subtasks**
- [x] Resolution order: framework-native (LangGraph `thread_id`, OpenAI Agents trace group, Claude Agent SDK `session_id`) → `telltale.session(id)` / `X-Session-Id` context → `TELLTALE_SESSION_ID` env → generated UUID per entry-point run
- [x] Context variable holding current session; `telltale.session(id)` context manager and middleware helpers for FastAPI/Starlette
- [x] Writes `gen_ai.conversation.id` and `telltale.session.source` on every span
- [x] Propagation helpers: `child_env()` returns env with `TELLTALE_SESSION_ID` + `traceparent` for subprocesses

**Test cases**
- [x] M01-T04-G1 LangGraph run with `thread_id="t-1"` → all spans carry session `t-1`, source `langgraph.thread_id`
- [x] M01-T04-G2 Inside `telltale.session("s-9")` → spans carry `s-9`
- [x] M01-T04-G3 Subprocess started with `child_env()` and its own `init()` → same session ID
- [x] M01-T04-G4 No source available → one generated UUID shared by all spans of that run
- [x] M01-T04-B1 Two concurrent asyncio tasks with different sessions → no cross-contamination
- [x] M01-T04-B2 Thread pool worker without context → falls back correctly, never inherits a stale session
- [x] M01-T04-B3 Malformed `TELLTALE_SESSION_ID` (empty) → ignored, fallback used

---

### - [x] M01-T05 — Endpoint tagger
**Subtasks**
- [x] Decorated spans keep their declared endpoint ID
- [x] Auto-instrumented spans: walk the stack to the first frame inside the target repo root; map `(file, symbol)` to an endpoint via the manifest
- [x] Unmatched → `telltale.endpoint.id = "unfitted"` plus `telltale.unfitted.frame` (file, function, line)
- [x] Cache frame → endpoint lookups for speed
- [x] Sets `X-Telltale-Endpoint` header on outgoing model HTTP requests when possible (used by the proxy, M02)

**Test cases**
- [x] M01-T05-G1 Call from a function listed in the manifest → correct endpoint ID
- [x] M01-T05-G2 Same function called from two places → same endpoint ID (keyed by callee symbol)
- [x] M01-T05-G3 Lookup cost stays under 50 µs after cache warm-up
- [x] M01-T05-B1 Call from an unlisted function → `unfitted` with the frame recorded
- [x] M01-T05-B2 No manifest present → every auto span `unfitted`, no crash
- [x] M01-T05-B3 Frames only inside site-packages (library-internal call) → walks to the first repo frame, not a library frame

---

### - [x] M01-T06 — Redaction processor
**Subtasks**
- [x] Runs `core.patterns.find_secrets` on every string attribute before export
- [x] Replaces matches with `[SECRET:<type>:<hash8>]`; records `telltale.redactions` (type, field, hash)
- [x] Truncates payloads above `TELLTALE_PAYLOAD_MAX_KB` (default 64) and sets `telltale.truncated=true`
- [x] Moves `telltale.input` / `telltale.output` content into span attributes in redacted form only

**Test cases**
- [x] M01-T06-G1 Prompt containing a canary AWS key → exported span has the placeholder, never the raw key
- [x] M01-T06-G2 `telltale.redactions` lists type `aws_access_key` and field `input`
- [x] M01-T06-G3 Same key twice → same hash8
- [x] M01-T06-B1 Inspect the raw OTLP bytes leaving the exporter: no canary value appears (grep test over all canaries)
- [x] M01-T06-B2 100 KB payload → truncated to 64 KB, flag set
- [x] M01-T06-B3 Non-UTF-8 bytes in an attribute → handled, no exception

---

### - [x] M01-T07 — Sample agents and SDK docs
**Subtasks**
- [x] `sdk/examples/raw_openai_agent.py`, `langgraph_agent.py`, `custom_loop_agent.py` (mock model server so they run offline)
- [x] `sdk/README.md`: install, `init()`, decorator, session, env vars, fail-open guarantees
- [x] Overhead benchmark script `sdk/bench/overhead.py` (feeds M14)

**Test cases**
- [x] M01-T07-G1 Each example runs offline and emits spans to a local file exporter
- [x] M01-T07-G2 Benchmark reports p95 overhead per call
- [x] M01-T07-B1 Examples run with `TELLTALE_ENABLED=false` and produce identical program output

---

## Module demo — `make demo-M01`
Runs the three example agents against the mock model server with a console/file exporter.
```
$ make demo-M01
langgraph_agent ..... 9 spans  session=t-demo (langgraph.thread_id)
  ep_3a91c2 support-agent › search_orders   tool_call  12 ms
  ep_77d0e1 support-agent › llm             llm_call   in=812 out=96
  redactions: aws_access_key in input → [SECRET:aws_access_key:3fa1b2c9]
custom_loop_agent ... 6 spans  session=6f1c… (generated)
  1 unfitted span: custom_loop_agent.py:ask_model:41
overhead p95 ........ 1.8 ms per call
```

## Acceptance
- [x] All three capture paths (provider SDK, framework, decorator) produce schema-conformant spans
- [x] No canary secret ever appears in exported bytes
- [x] SDK never raises into host code in any test
- [x] p95 overhead measured and recorded in the progress report
