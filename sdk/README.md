# telltale-sdk — capture SDK

The Telltale module that runs **inside** the agent being monitored. One `init()` call
auto-instruments known model SDKs and frameworks; one decorator covers custom code. Every
span gets a session ID, an endpoint ID and secret redaction before it leaves the process.
It never raises into, blocks or noticeably slows the agent.

## Install

```bash
pip install telltale-sdk                       # core: OpenTelemetry + OTLP/HTTP export
pip install 'telltale-sdk[openai,langchain]'   # + the instrumentors you need
```

| Extra | Instruments | Instrumentor |
|---|---|---|
| `openai` | `openai` | OpenInference |
| `anthropic` | `anthropic` | OpenInference |
| `litellm` | `litellm` | OpenInference |
| `langchain` | `langchain` / `langgraph` | OpenInference |
| `google-genai` | `google.genai` | OpenInference |
| `bedrock` | `boto3` (Bedrock) | OpenInference |
| `mistralai` | `mistralai` | OpenInference |
| `cohere` | `cohere` | OpenLLMetry |
| `ollama` | `ollama` | OpenLLMetry |

OpenInference is used first; OpenLLMetry only where OpenInference has no instrumentor, so
each library has exactly one instrumentor. When LangChain wraps a provider SDK, only the
LangChain span is kept, so each model call is one `llm_call` span.

In this monorepo: `uv sync --all-packages --all-extras` installs every extra and the test
dependencies.

## `init()`

```python
import telltale

telltale.init(
    service="support-agent",  # default: manifest `repo`, else script name
    session_from="langgraph.thread_id",  # default: manifest `session.source`
    manifest="telltale.yaml",  # missing file → auto spans are `unfitted`
    endpoint=None,  # collector base URL; default OTEL_EXPORTER_OTLP_ENDPOINT
)
```

- Returns `True` when capturing, `False` when disabled. Never raises.
- A second call is a no-op. If the host already has an OpenTelemetry `TracerProvider`,
  Telltale adds its processors to it.
- Pipeline: session resolver → endpoint tagger → bounded export queue. A worker thread
  normalises attributes (`telltale_core.normalize`), redacts and truncates, then exports.
- `telltale.flush()`, `telltale.shutdown()` (also at exit, bounded by
  `sdk.flush_timeout_s`), `telltale.status()`, `telltale.dropped_spans()`.

## `@telltale.capture` and `telltale.span()`

```python
@telltale.capture(endpoint="ep_7f3a91", kind="tool")
def search_orders(customer_id: str): ...


@telltale.capture(endpoint="ep_2c81d0", kind="llm", parse="custom_client")
def ask_model(prompt: str) -> dict: ...


with telltale.span("plan", endpoint="ep_9d0e11", kind="llm") as s:  # s: telltale.SpanHandle
    s.record_input(prompt)
    s.usage(model="inhouse-7b", input_tokens=812, output_tokens=96)
```

- Works on sync, async, generator and async-generator functions; keeps signature, docstring
  and `__wrapped__`.
- Records arguments by name (`telltale.input`), result (`telltale.output`), exception and
  latency. Objects that aren't JSON become their `repr`.
- `kind`: `llm`, `tool`, `shell`, `file`, `network`, `handoff` (sets `telltale.event.type`).
- `parse=` names a mapping in `telltale.yaml` (dotted paths into `result` / `args`) or a
  function registered with `telltale.register_parser(name, fn)`:

  ```yaml
  parsers:
    custom_client:
      model: result.model
      input_tokens: result.usage.prompt_tokens
      output_tokens: result.usage.completion_tokens
      input: args.prompt
      output: result.choices.0.message.content
  ```

## Sessions

First match wins:

1. Framework-native: LangGraph `thread_id`, OpenAI Agents trace group, or
   `telltale.framework_session(id, "claude_agent_sdk.session_id")`.
2. `with telltale.session("s-9"):` or the `X-Session-Id` header via
   `app.add_middleware(telltale.SessionMiddleware)` (any ASGI app).
3. `TELLTALE_SESSION_ID` env (empty or malformed values are ignored).
4. One generated UUID per process run.

Every span carries `gen_ai.conversation.id` and `telltale.session.source`;
`telltale.current_session()` returns `(id, source)` for code running now. For
subprocesses, pass `env=telltale.child_env()`: it adds `TELLTALE_SESSION_ID` and the W3C
`traceparent`, so the child joins the same session and trace.

## Endpoints

Decorated spans keep their declared endpoint. Auto-instrumented spans walk the stack to
the first frame inside the repo (skipping site-packages, virtualenvs, the stdlib and
Telltale) and look up `(file, symbol)` in the manifest. No match →
`telltale.endpoint.id = "unfitted"` plus `telltale.unfitted.frame` (`{file, function,
line}`). Outgoing model HTTP requests get `X-Telltale-Endpoint` and `X-Session-Id` headers
for the proxy.

## Redaction

Before export, every string attribute, event attribute, status message and span name runs
through `telltale_core.patterns.redact`: secrets become `[SECRET:<type>:<hash8>]`, and
`telltale.redactions` lists `{type, field, hash}`. Strings over `TELLTALE_PAYLOAD_MAX_KB`
(default 64) are cut on a UTF-8 boundary (never mid-placeholder) and `telltale.truncated`
is set. Invalid UTF-8 is escaped.

## Configuration

| Setting | Default | Meaning |
|---|---|---|
| `TELLTALE_ENABLED` | `true` | Kill switch: `false` makes `init()` and decorators no-ops |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `collector.otlp_http` (`http://localhost:4318`) | Collector base URL (`/v1/traces` appended) |
| `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` | — | Full traces URL (used as-is) |
| `TELLTALE_SESSION_ID` | — | Session for this process (set by `child_env()`) |
| `TELLTALE_COMMIT` | `git rev-parse --short HEAD` | Commit stamped as `telltale.repo.commit` |
| `TELLTALE_PAYLOAD_MAX_KB` | `sdk.payload_max_kb` (64) | Truncation limit |
| `sdk.capture_content` / `TELLTALE__SDK__CAPTURE_CONTENT` | `true` | `false` drops prompt/response content |
| `sdk.exporter` / `TELLTALE__SDK__EXPORTER` | `otlp` | `otlp`, `file`, `console`, `none` |
| `sdk.export_path` | `telltale-spans.jsonl` | OTLP/JSON lines file for `exporter: file` |
| `sdk.queue_size` | 2048 | Bounded export queue; drops and counts when full |
| `sdk.flush_timeout_s` | 2.0 | Max time spent flushing at exit |

`sdk.*` keys come from `telltale.config.yaml` / `TELLTALE__SDK__KEY` (`telltale_core.config`);
the flat variables above override them; `init()` arguments override both.

## Fail-open guarantees

- `init()` never raises: any setup error (bad config, corrupt manifest) is logged once and
  Telltale stays off for the process.
- The host thread only appends finished spans to a bounded queue; when it is full, spans are
  dropped and counted (`telltale.sdk.dropped_spans` on later spans). An unreachable
  collector costs drops, not latency.
- Decorators re-raise the wrapped function's own exceptions unchanged (same object, same
  traceback) and swallow only Telltale's errors, including bugs in `parse=` mappings.
- Logs go to the stdlib `telltale` logger; the SDK never configures logging or writes to
  stdout.
- Measured overhead (`sdk/bench/overhead.py`): about 0.2–0.3 ms p95 per auto-instrumented
  model call, about 15–40 µs per decorated call.

## Examples and testing helpers

```bash
uv run python sdk/examples/langgraph_agent.py     # also raw_openai_agent.py, custom_loop_agent.py
make demo-M01                                     # all three + summary + benchmark
```

Examples run offline against `telltale.testing.MockModelServer` (OpenAI + Anthropic
formats, streaming, usage and cache tokens, scripted tool calls and errors; also
`python -m telltale.testing --port 8765`). `telltale.testing` also has `CollectorStub` (an
OTLP/HTTP receiver keeping raw bytes) and `reset()` for tests. `init()` never imports it.
