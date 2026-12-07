# telltale-core — shared contracts

Owned by M00. Every other module imports these instead of defining its own. Change them only additively, log the change in `DECISIONS.md` and under **Contract changes** in your progress report (`CLAUDE.md` §2).

| Module | What it holds |
|---|---|
| `telltale_core.schema` | Span attribute names (OTel GenAI + `telltale.*`), `EventType`, `CaptureLayer`, `Position`, `EndpointKind`, `EndpointStatus`, `NameSource`, `SensorName` |
| `telltale_core.models` | Pydantic v2 models (below); strict (`extra="forbid"`) |
| `telltale_core.ids` | `endpoint_id(repo_id, file_path, symbol_path, call_kind, extend=False)` → `ep_` + 6 (or 8) hex |
| `telltale_core.manifest` | `telltale.yaml` model, `load_manifest`, `save_manifest` (keeps comments), `merge_names` (never overwrites locked names), `default_profile(kind)`, `default_profile_for_event`, `profile_for` |
| `telltale_core.patterns` | `SECRET_PATTERNS`, `find_secrets`, `redact` (`[SECRET:<type>:<hash8>]`), `hash8`, `shannon_entropy`, `high_entropy_tokens` |
| `telltale_core.canary` | `load_canaries`, `load_examples`, `load_clean` (test data; canaries stored in two parts) |
| `telltale_core.config` | `load_config` (flags → env `TELLTALE__SECTION__KEY` → `telltale.config.yaml` → defaults), `Settings`, `masked_dump` |
| `telltale_core.backends` | `StorageBackend`, `QueueBackend`, `ComputeRuntime` protocols, `SandboxSpec` |
| `telltale_core.contract` | `assert_matches_openapi(response, path, method, status)` for contract tests |
| `core/sql/schema.sql` | DuckDB DDL (idempotent) |
| `core/api/openapi.yaml` | Server REST + SSE contract (OpenAPI 3.1) |
| `core/api/decide.yaml` | Decision model service contract |
| `core/schemas/*.json` | JSON schemas of the models (`make schemas`) |

```python
from telltale_core.config import load_config
from telltale_core.ids import endpoint_id
from telltale_core.patterns import redact

settings = load_config()  # storage/queue/compute/models from config
eid = endpoint_id("support-agent", "src/tools.py", "search_orders", "tool")  # 'ep_…'
safe = redact("key=AKIA…").text  # secrets → [SECRET:aws_access_key:3fa1b2c9]
```

## Models — one example each

Examples come from `telltale_core.examples` (also used in tests); `core/tests/unit/test_m00_readme.py` checks every block below still validates.

Enums: `Severity` = `info, low, medium, high`; `FindingState` = `needs_review, suspicious, confirmed, false_positive`.

### Evidence

```json
{
  "field": "input",
  "start": 118,
  "end": 150,
  "excerpt": "key=[SECRET:aws_access_key:3fa1b2c9]"
}
```

### Reading

```json
{
  "label": "secret.aws_access_key",
  "severity": "high",
  "confidence": 0.99,
  "evidence": {
    "field": "input",
    "start": 118,
    "end": 150,
    "excerpt": "key=[SECRET:aws_access_key:3fa1b2c9]"
  },
  "reading_id": "rd_0001",
  "span_id": "b7ad6b7169203331",
  "session_id": "t-demo",
  "endpoint_id": "ep_77d0e1",
  "sensor": "secret_leak",
  "sensor_version": "1.0.0",
  "fallback": false,
  "created_at": "2026-12-01T09:00:00Z"
}
```

### Finding

```json
{
  "finding_id": "fd_0001",
  "sensor": "secret_leak",
  "label": "secret.aws_access_key",
  "group_key": "secret_leak|ep_77d0e1|secret.aws_access_key|3fa1b2c9",
  "session_id": "t-demo",
  "endpoint_id": "ep_77d0e1",
  "severity": "high",
  "confidence": 0.99,
  "state": "needs_review",
  "occurrences": 2,
  "first_reading": "rd_0001",
  "last_reading": "rd_0002",
  "text": {
    "what": "Credential sent to a model",
    "why": "An AWS access key in a prompt leaves your machine and may be logged by the provider",
    "where": "support-agent › llm, session t-demo, step 3",
    "what_to_do": "Rotate the key and keep secrets out of the agent's context"
  },
  "step": 3,
  "created_at": "2026-12-01T09:00:00Z",
  "updated_at": "2026-12-01T09:00:00Z"
}
```

### SpanRecord

```json
{
  "span_id": "b7ad6b7169203331",
  "trace_id": "0af7651916cd43dd8448eb211c80319c",
  "parent_span_id": "00f067aa0ba902b7",
  "session_id": "t-demo",
  "endpoint_id": "ep_77d0e1",
  "event_type": "llm_call",
  "name": "chat claude",
  "provider": "anthropic",
  "model": "claude-sonnet",
  "capture_layer": "L1",
  "input_tokens": 1520,
  "output_tokens": 210,
  "cache_read": 0,
  "cache_write": 0,
  "latency_ms": 812.5,
  "status": "ok",
  "loop_step": 3,
  "commit_sha": "a3f9c2",
  "payload_hash": "ph_9b1c2d",
  "started_at": "2026-12-01T09:00:00Z",
  "attributes": {}
}
```

### PayloadRecord

```json
{
  "payload_hash": "ph_9b1c2d",
  "input_redacted": "Use key=[SECRET:aws_access_key:3fa1b2c9] to list buckets",
  "output_redacted": "Listing buckets...",
  "size_bytes": 74,
  "truncated": false,
  "expires_at": "2026-12-08T09:00:00Z"
}
```

### SessionRecord

```json
{
  "session_id": "t-demo",
  "source": "langgraph.thread_id",
  "repo_id": "support-agent",
  "agent": "support-agent",
  "started_at": "2026-12-01T09:00:00Z",
  "ended_at": "2026-12-01T09:04:00Z",
  "calls": 41,
  "input_tokens": 18402,
  "output_tokens": 2210,
  "cache_tokens": 0,
  "cost_usd": 0.09
}
```

### EndpointRecord

```json
{
  "endpoint_id": "ep_7f3a91",
  "repo_id": "support-agent",
  "name": "support-agent › search_orders",
  "description": "Looks up a customer's past orders",
  "position": "outlet",
  "kind": "tool",
  "file": "src/tools.py",
  "symbol": "search_orders",
  "layer": "L3",
  "data_categories": [
    "customer_id",
    "order_history"
  ],
  "sensor_profile": [
    "secret_leak",
    "prompt_injection",
    "loop_detector"
  ],
  "name_source": "llm",
  "name_locked": false,
  "name_confidence": 0.92,
  "name_model": "scanner-model",
  "code_hash": "9b1c4e",
  "status": "active",
  "first_seen_scan": "sc_8f21",
  "named_at": "2026-12-01T09:00:00Z",
  "calls": 0
}
```

### SensorContext

```json
{
  "span": {
    "span_id": "b7ad6b7169203331",
    "trace_id": "0af7651916cd43dd8448eb211c80319c",
    "parent_span_id": "00f067aa0ba902b7",
    "session_id": "t-demo",
    "endpoint_id": "ep_77d0e1",
    "event_type": "llm_call",
    "name": "chat claude",
    "provider": "anthropic",
    "model": "claude-sonnet",
    "capture_layer": "L1",
    "input_tokens": 1520,
    "output_tokens": 210,
    "cache_read": 0,
    "cache_write": 0,
    "latency_ms": 812.5,
    "status": "ok",
    "loop_step": 3,
    "commit_sha": "a3f9c2",
    "payload_hash": "ph_9b1c2d",
    "started_at": "2026-12-01T09:00:00Z",
    "attributes": {}
  },
  "payload": {
    "payload_hash": "ph_9b1c2d",
    "input_redacted": "Use key=[SECRET:aws_access_key:3fa1b2c9] to list buckets",
    "output_redacted": "Listing buckets...",
    "size_bytes": 74,
    "truncated": false,
    "expires_at": "2026-12-08T09:00:00Z"
  },
  "recent_spans": [
    {
      "span_id": "b7ad6b7169203331",
      "trace_id": "0af7651916cd43dd8448eb211c80319c",
      "parent_span_id": "00f067aa0ba902b7",
      "session_id": "t-demo",
      "endpoint_id": "ep_77d0e1",
      "event_type": "llm_call",
      "name": "chat claude",
      "provider": "anthropic",
      "model": "claude-sonnet",
      "capture_layer": "L1",
      "input_tokens": 1520,
      "output_tokens": 210,
      "cache_read": 0,
      "cache_write": 0,
      "latency_ms": 812.5,
      "status": "ok",
      "loop_step": 3,
      "commit_sha": "a3f9c2",
      "payload_hash": "ph_9b1c2d",
      "started_at": "2026-12-01T09:00:00Z",
      "attributes": {}
    }
  ],
  "endpoint": {
    "endpoint_id": "ep_7f3a91",
    "repo_id": "support-agent",
    "name": "support-agent › search_orders",
    "description": "Looks up a customer's past orders",
    "position": "outlet",
    "kind": "tool",
    "file": "src/tools.py",
    "symbol": "search_orders",
    "layer": "L3",
    "data_categories": [
      "customer_id",
      "order_history"
    ],
    "sensor_profile": [
      "secret_leak",
      "prompt_injection",
      "loop_detector"
    ],
    "name_source": "llm",
    "name_locked": false,
    "name_confidence": 0.92,
    "name_model": "scanner-model",
    "code_hash": "9b1c4e",
    "status": "active",
    "first_seen_scan": "sc_8f21",
    "named_at": "2026-12-01T09:00:00Z",
    "calls": 0
  }
}
```

### AgentReport

```json
{
  "agent": "discover.call_sites",
  "inputs": {
    "files": 12
  },
  "findings": [
    {
      "kind": "llm_call",
      "file": "src/agent.py",
      "line": 41,
      "symbol": "plan_reply",
      "source": "rule",
      "confidence": 1.0,
      "detail": {}
    }
  ],
  "actions": [
    {
      "action": "mark_endpoint",
      "reason": "anthropic messages.create"
    }
  ],
  "tokens_in": 0,
  "tokens_out": 0,
  "cost_usd": 0.0,
  "errors": [],
  "started_at": "2026-12-01T09:00:00Z",
  "finished_at": "2026-12-01T09:00:00Z"
}
```

### ScanReport

```json
{
  "scan_id": "sc_8f21",
  "repo_id": "support-agent",
  "commit_sha": "a3f9c2",
  "type": "full",
  "status": "succeeded",
  "started_at": "2026-12-01T09:00:00Z",
  "finished_at": "2026-12-01T09:00:00Z",
  "branch": "telltale/instrument-sc_8f21",
  "coverage_before": 0.0,
  "coverage_after": 1.0,
  "endpoints": [
    {
      "endpoint_id": "ep_7f3a91",
      "repo_id": "support-agent",
      "name": "support-agent › search_orders",
      "description": "Looks up a customer's past orders",
      "position": "outlet",
      "kind": "tool",
      "file": "src/tools.py",
      "symbol": "search_orders",
      "layer": "L3",
      "data_categories": [
        "customer_id",
        "order_history"
      ],
      "sensor_profile": [
        "secret_leak",
        "prompt_injection",
        "loop_detector"
      ],
      "name_source": "llm",
      "name_locked": false,
      "name_confidence": 0.92,
      "name_model": "scanner-model",
      "code_hash": "9b1c4e",
      "status": "active",
      "first_seen_scan": "sc_8f21",
      "named_at": "2026-12-01T09:00:00Z",
      "calls": 0
    }
  ],
  "patches": [
    {
      "file": "src/tools.py",
      "added_lines": 3,
      "removed_lines": 0,
      "diff": "+..."
    }
  ],
  "verify": {
    "ast_ok": true,
    "ast_violations": [],
    "tests_passed": 12,
    "tests_total": 12,
    "baseline_failures": [],
    "smoke_spans": 9,
    "session_ok": true,
    "endpoints_matched": 4,
    "endpoints_expected": 4,
    "attempts": 1,
    "passed": true,
    "failures": []
  },
  "gaps": [],
  "regression_alerts": [],
  "agent_reports": [
    {
      "agent": "discover.call_sites",
      "inputs": {
        "files": 12
      },
      "findings": [
        {
          "kind": "llm_call",
          "file": "src/agent.py",
          "line": 41,
          "symbol": "plan_reply",
          "source": "rule",
          "confidence": 1.0,
          "detail": {}
        }
      ],
      "actions": [
        {
          "action": "mark_endpoint",
          "reason": "anthropic messages.create"
        }
      ],
      "tokens_in": 0,
      "tokens_out": 0,
      "cost_usd": 0.0,
      "errors": [],
      "started_at": "2026-12-01T09:00:00Z",
      "finished_at": "2026-12-01T09:00:00Z"
    }
  ],
  "tokens_in": 4100,
  "tokens_out": 380,
  "cost_usd": 0.004
}
```
