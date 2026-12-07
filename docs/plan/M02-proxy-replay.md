# M02 — Model proxy and replay

- **Purpose:** A LiteLLM proxy that every target's model calls pass through. It emits one span per model request (the L0 safety net) and can record and replay model responses so demos and evals run offline and reproducibly.
- **Depends on:** M00
- **Provides:** proxy container, Telltale callback, cassette store, record/replay modes.
- **Owns folders:** `bridges/proxy/`, proxy service in `deploy/`
- **Design refs:** LLD "Claude Code and proxy capture" (proxy part), "Demo app and orchestrator" (live and replay).

---

## Tasks

### - [x] M02-T01 — Proxy service
**Subtasks**
- [x] `bridges/proxy/config.yaml`: LiteLLM proxy routes for Anthropic and OpenAI models used by demo targets (model names from env)
- [x] Add `litellm-proxy` service to `deploy/docker-compose.yml` on port 4000, keys from `.env`
- [x] Health endpoint check in `make up` (added by the orchestrator at merge: `make up` starts collector + litellm-proxy and waits for `/health/liveliness`)
- [x] Document base-URL env vars for targets (`ANTHROPIC_BASE_URL`, `OPENAI_BASE_URL`)

**Test cases**
- [x] M02-T01-G1 OpenAI-format request through the proxy reaches a mock upstream and returns its response unchanged
- [x] M02-T01-G2 Anthropic-format request likewise
- [x] M02-T01-B1 Missing upstream key → proxy returns a clear 401-style error, does not crash
- [x] M02-T01-B2 Upstream timeout → proxy returns an error within the configured timeout

---

### - [x] M02-T02 — Telltale callback (proxy spans)
**Subtasks**
- [x] LiteLLM custom callback emitting one OTLP span per request: provider, model, tokens (incl. cache), latency, status, `telltale.capture.layer = L0`
- [x] Reads `X-Telltale-Endpoint`, `traceparent` and `X-Session-Id` headers when present
- [x] Redacts request and response content with `core.patterns` before export
- [x] Never delays the response to the caller (export off the request path)

**Test cases**
- [x] M02-T02-G1 Request with `traceparent` → proxy span shares the trace ID
- [x] M02-T02-G2 Token counts match the upstream usage block
- [x] M02-T02-G3 Canary key in prompt → redacted in the proxy span
- [x] M02-T02-B1 Collector down → response still returned; latency added under 20 ms p95
- [x] M02-T02-B2 Request without any Telltale headers → span still emitted with endpoint unset

---

### - [x] M02-T03 — Cassette recording
**Subtasks**
- [x] Cassette format: one JSONL file per scenario; key = sha256 of normalised request (model, messages, tools, temperature; volatile fields such as timestamps and IDs stripped)
- [x] Record mode (`TELLTALE_PROXY_MODE=record`, `TELLTALE_CASSETTE=<path>`): forward upstream, store request key + response (including streamed chunks)
- [x] Redact secrets in stored cassettes except canary values needed for sensors to fire (configurable allowlist of canary hashes)
- [x] Script mode (`proxy.mode: script`, D-08): answer the Nth request of a run with the Nth response from a scenario's scripted responses file (provider-format messages, tool calls, streaming), and write each request key + response to the cassette, so scripted runs become normal replayable cassettes with no API key

**Test cases**
- [x] M02-T03-G1 Recording a two-call conversation writes two entries
- [x] M02-T03-G2 Streaming response recorded chunk by chunk
- [x] M02-T03-B1 Recording the same request twice keeps the first unless `--overwrite`
- [x] M02-T03-B2 Real (non-canary) secret in a response is redacted in the cassette file
- [x] M02-T03-G3 Script mode with 3 scripted responses answers 3 requests in order and writes a cassette that then replays identically in replay mode
- [x] M02-T03-B3 Script mode receives more requests than scripted responses → HTTP error naming the scenario and request number; partial cassette not saved as complete

---

### - [x] M02-T04 — Cassette replay
**Subtasks**
- [x] Replay mode (`TELLTALE_PROXY_MODE=replay`): answer from the cassette, never call upstream; same streaming shape as recorded
- [x] Strict mode: unknown request → HTTP 404 with the request key; lenient mode: nearest match by messages prefix
- [x] Proxy spans are still emitted in replay mode (flagged `telltale.replay=true`)

**Test cases**
- [x] M02-T04-G1 Replaying a recorded session returns identical responses offline (network disabled)
- [x] M02-T04-G2 Two replay runs produce identical span content apart from timestamps
- [x] M02-T04-B1 Unknown request in strict mode → 404 with the key, agent sees a normal API error
- [x] M02-T04-B2 Corrupt cassette line → clear error naming the line number

---

## Module demo — `make demo-M02`
```
$ make demo-M02
proxy ............... up on :4000 (mode=record, upstream=mock)
call 1 .............. 200  span L0 model=claude-sonnet in=420 out=88 trace=4bf9…
cassette ............ fixtures/scenarios/_demo/cassette.jsonl (1 entry)
proxy ............... restarted (mode=replay, network off)
call 1 (replay) ..... 200  identical response  span L0 replay=true
unknown request ..... 404 key=9e1c…
```

## Acceptance
- [x] Every model call through the proxy yields exactly one L0 span
- [x] Replay works with networking disabled
- [x] Proxy failures never stop the caller from getting an answer or a clean error
