# telltale-proxy: model proxy, L0 spans, record/replay/script

A LiteLLM proxy on `:4000` that the target agents' model calls go through. Every call
gives **one L0 span**, and model responses can be recorded, replayed offline, or scripted.

```
agent SDK ──► LiteLLM proxy :4000 ──► Telltale cassette upstream (127.0.0.1:4001) ──► provider
               │ telltale_proxy.callback          live / record: forward (adds the real key)
               └► OTLP span (L0) → collector      replay: from cassette · script: from script.yaml
```

LiteLLM is not modified. It routes every model to the Telltale upstream, so every mode takes
the same path and emits the same span (DECISIONS.md M02-Q2). Claude Code traffic does
**not** go through the proxy. Hooks and its own OTel capture it (M02-Q3, M11).

## Pointing a target at the proxy

Set these in the **target's** environment (see `.env.example`):

| Variable | Value | Notes |
|---|---|---|
| `ANTHROPIC_BASE_URL` | `http://localhost:4000` | Anthropic SDK (`/v1/messages`) |
| `OPENAI_BASE_URL` | `http://localhost:4000/v1` | OpenAI SDK (`/v1/chat/completions`) |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` | the proxy master key | not a provider key; the proxy holds those |

Optional request headers: `X-Session-Id` (→ `gen_ai.conversation.id`), `X-Telltale-Endpoint`
(→ `telltale.endpoint.id`, set by the SDK) and `traceparent` (span joins the caller's trace).

## Running

```bash
# local process (needs TELLTALE__PROXY__MASTER_KEY)
uv run python -m telltale_proxy serve --set proxy.mode=replay \
    --set proxy.cassette=fixtures/scenarios/_demo/cassette.jsonl [--offline]
# container (keys and mode from .env)
docker compose -f deploy/docker-compose.yml up -d --build litellm-proxy
# validate a cassette or script
uv run python -m telltale_proxy check fixtures/scenarios/<target>/cassette.jsonl
```

`--offline` blocks every outbound connection to a public address in the launcher and in the
LiteLLM process. Only loopback, private and link-local addresses are allowed. Replay never needs more.

## Starting without a cassette; switching scenarios at runtime

In `replay`, `script` and `record` modes the proxy may start with nothing loaded (e.g. `make up`
before a scenario is chosen). It reports healthy, and model calls get a provider-shaped
HTTP 400 "no cassette loaded … load one with POST /_telltale/load". Load or switch without
restarting via the admin API on the upstream port (`proxy.upstream_port`, published on
`127.0.0.1:4001` by compose). The master key is required as bearer token or `x-api-key`:

```bash
curl -X POST localhost:4001/_telltale/load -H "Authorization: Bearer $TELLTALE__PROXY__MASTER_KEY" \
     -d '{"mode": "replay", "cassette": "_demo/cassette.jsonl"}'
curl -X POST localhost:4001/_telltale/load -H "Authorization: Bearer $KEY" \
     -d '{"mode": "script", "script": "react-agent/script.yaml"}'    # cassette defaults next to it
curl localhost:4001/_telltale/state -H "Authorization: Bearer $KEY"  # mode, cassette, entries, complete, ...
curl -X POST localhost:4001/_telltale/reset -H "Authorization: Bearer $KEY"  # new run / replay counters
```

- `mode` is `replay`, `script` or `record`; when omitted the current mode is kept.
- Paths must lie under `proxy.cassette_dir`. A relative path is taken from the cwd if that
  lands inside the folder (e.g. `fixtures/scenarios/_demo/cassette.jsonl`), else from the
  folder. Anything outside is rejected with 400.
- Loading is atomic. A bad file (corrupt, incomplete, invalid script) returns 400 and the
  active cassette is kept.
- The upstream's model routes accept only LiteLLM's internal key (derived from the master key),
  so traffic can't bypass LiteLLM and its L0 span. `telltale.replay` on spans follows the
  upstream's `x-telltale-replay` header, so it stays right after a runtime mode switch.

## Settings (`telltale.config.yaml` → `proxy:`; env `TELLTALE__PROXY__<KEY>`)

| Key | Default | Meaning |
|---|---|---|
| `mode` | `replay` | `live`, `record`, `replay`, `script` (env alias `TELLTALE_PROXY_MODE`) |
| `cassette` | null | cassette file at start-up (env alias `TELLTALE_CASSETTE`); null = start unloaded |
| `cassette_dir` | `fixtures/scenarios` | root for runtime loads; paths outside are rejected |
| `script` | null | scripted responses file (env alias `TELLTALE_PROXY_SCRIPT`) |
| `strict` | `true` | replay miss → 404 with key; `false` = nearest entry by messages prefix |
| `overwrite` | `false` | record: replace an existing entry with the same key |
| `timeout_s` | `60` | upstream timeout; the caller gets a 504-style error within it |
| `canary_allowlist` | null | hash8s kept verbatim in cassettes; null = all `fixtures/canary` canaries |
| `upstream_port` | `4001` | port of the cassette upstream (and its admin API) |
| `upstream_host` | `127.0.0.1` | bind address of the upstream (`0.0.0.0` in the container) |
| `anthropic_base` / `openai_base` | provider URLs | used in live/record only |
| `master_key` | null | required; callers authenticate with it |

Model routing (`config.yaml`): `TELLTALE_PROXY_ANTHROPIC_MODEL` (alias, default
`claude-sonnet`) → `TELLTALE_PROXY_ANTHROPIC_UPSTREAM_MODEL` (real id, default the alias);
the same for `TELLTALE_PROXY_OPENAI_MODEL` (default `gpt-default`). Any other `claude-*`,
`gpt-*`, `o*`, `anthropic/*` and `openai/*` name passes through unchanged.

## L0 span

`chat <model>` (CLIENT): `gen_ai.operation.name=chat`, `gen_ai.provider.name`,
`gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`/`output_tokens`,
`telltale.usage.cache_read`/`cache_write`, `telltale.capture.layer=L0`,
`telltale.event.type=llm_call`, `telltale.endpoint.id` (header), `gen_ai.conversation.id`
(header), `telltale.input`/`telltale.output` (redacted with `telltale_core.patterns`, capped at
`sdk.payload_max_kb`, `telltale.truncated`), `telltale.redactions`, and `telltale.replay=true`
in replay/script mode. Latency is the span's duration. Status is ERROR for failed calls
(`error.type`). Export runs on a background thread through a BatchSpanProcessor, so a slow or
dead collector never delays the caller.

## Cassette format (`*.jsonl`, one file per scenario)

```json
{"telltale_cassette": 1, "scenario": "_demo", "mode": "record", "complete": true, "incomplete_reason": null, "entries": 1}
{"sha256": "<sha256>", "seq": 0, "format": "anthropic", "request": {"format": "anthropic", "model": "claude-sonnet", "messages": [...], "stream": false}, "response": {"status": 200, "body": {...}}, "redactions": []}
```

- `sha256` (the request key) = sha256 of the canonical JSON of `request`: the normalised request (format, model,
  system, messages, tools, tool_choice, temperature, stream) with volatile values replaced
  (tool-call IDs renumbered, UUIDs → `<uuid>`, ISO dates/timestamps → `<ts>`,
  `cache_control` dropped) and secrets redacted. A cassette can therefore be re-validated
  on its own.
- Streamed responses store every SSE event (`"stream": [{"event": ..., "data": ...}]`), so
  replay has the same streaming shape.
- Secrets in requests and responses are redacted (`[SECRET:<type>:<hash8>]`). Canary values
  on the allowlist are kept, so sensors fire on replay.
- Record keeps the first entry for a key unless `overwrite`. Script mode appends every
  request. Replay serves the k-th occurrence of a key with its k-th entry, then repeats the last.
- `complete: false` cassettes (an interrupted or over-run script) are refused by replay.
- Corrupt files fail at start-up with the line number (`check` prints the same).

## Scripted responses (`proxy.mode: script`, D-08)

`fixtures/scenarios/<target>/script.yaml`. Request N of a run gets response N, rendered in
the caller's format (OpenAI or Anthropic, streaming or not). Each request and its response
are written to the cassette, so the run can then be replayed in `replay` mode with no API key.

```yaml
version: 1
scenario: react-agent-secret-leak     # optional; default = parent folder name
responses:
  - text: "Let me read the config."   # assistant text
    tool_calls:                        # optional
      - name: read_file
        input: {path: ".env"}
        id: toolu_01                   # optional; default "<toolu_|call_><scenario>-<n>_<i>"
    stop_reason: tool_use              # optional; inferred (tool_use/end_turn, tool_calls/stop)
    usage: {input_tokens: 420, output_tokens: 88, cache_read: 0, cache_write: 0}  # optional; estimated
  - raw:                               # verbatim provider body; format must match the request
      format: openai
      body: {id: chatcmpl-x, object: chat.completion, choices: [...], usage: {...}}
  - error: {status: 429, message: "rate limited"}   # provider-shaped error reply
```

Each response has exactly one of `text`/`tool_calls`, `raw` or `error`. Unknown keys are
rejected. If a run gets more requests than there are responses, the extra request gets HTTP 400
naming the scenario and request number, and the cassette is saved as incomplete.
`POST http://127.0.0.1:4001/_telltale/reset` starts a new run (response 1, fresh cassette).
`GET /_telltale/status` shows progress.
