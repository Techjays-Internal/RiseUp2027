# Spike: Pydantic AI (2026-12-04)

`pydantic-ai-slim[openai]` 2.78.0, in its own venv `.venv-pydantic`. Agent: `triage/agent_pydantic.py`, 156 lines; `agent_raw.py` is 97. It is not registered in `AGENTS` yet.

## Status: works
Live on `claude/haiku` through SubAPI, graded with `evals/graders.grade`. Traces are in `runs/spikes/pydantic_ai/`.

| Scenario | Status | Category / service | Pass | Steps | Tool calls | Tokens (in+out) | Model latency |
|---|---|---|---|---|---|---|---|
| s01_db_connection_leak | submitted | db_connection_leak / checkout-api | ✅ | 9 | 18 | 67,479 + 7,679 | 64.9 s |
| s06_disk_full | submitted | disk_full / orders-db | ✅ | 6 | 12 | 38,736 + 4,980 | 49.0 s |

The model made two tool calls per step on average.

## The needs from the DECISIONS.md table
- **OpenAI-compatible base URL + emulated tool calls:** works, using `OpenAIChatModel(model, provider=OpenAIProvider(base_url=...))`. One fix was needed (see Friction). The emulated tool calls parsed fine.
- **Human approval before an action:** built in, though not tried here. A tool can be marked `requires_approval=True`, and the run then ends with `DeferredToolRequests`. You resume it with `ToolApproved` / denial results (`pydantic_ai/_deferred.py`).
- **Model swap by config:** the model name goes into `OpenAIChatModel`. `run(model=...)` / `--model` work as they do with raw.
- **Per-step tokens and latency trace:** not automatic in the same format. I iterate `agent.iter()` nodes, logging `model_call` from each `CallToolsNode.model_response.usage` and timing it from the preceding `ModelRequestNode`. Tool calls are logged inside each tool function with the same fields as raw, so the graders read them unchanged. Native tracing is through Logfire/OpenTelemetry (not used).
- **Structured, validated final output:** a strong fit. `output_type=ToolOutput(Report, name="submit_report")` keeps the report a tool call, as SubAPI needs, and validates it as a pydantic model. `@agent.output_validator` runs `check_report` and raises `ModelRetry` so the model fixes its report. This retry path is wired but was never triggered: both live reports passed first time. The submit_report call is logged as a `tool_call` event too.
- **Doesn't send rejected params:** no temperature, max_tokens etc. are sent by default. It *does* send `function.strict` by default (see Friction).

## Friction
1. The first live call failed before reaching the model (no allowance spent):
   `ModelRequestRejectedError: status_code: 400 ... 'Strict native function calling is unavailable. Omit function.strict, set it to false for emulation, or enable SUBAPI_IGNORE_UNSUPPORTED_PARAMS.'`
   Fix: `profile=OpenAIModelProfile(openai_supports_strict_tool_definition=False)`.
2. `agent.iter` is async-only. `AttributeError: 'Agent' object has no attribute 'iter_sync'`. The sync `run()` interface wraps it in `asyncio.run`, which will clash if it is ever called from inside an event loop.
3. A large "observability: off" Logfire banner prints on first use. `PYDANTIC_AI_NO_BANNER=1` silences it.
4. The tool signatures are re-declared as typed Python functions, so the JSON schemas in `triage/tools.py` are duplicated, not reused. In exchange, the framework validates the arguments, which SubAPI doesn't do.
5. The installed version is 2.x, with a large API surface. The `pydantic_ai` docs/examples I remembered were partly out of date (`iter_sync`).

`client=` takes a Pydantic AI `Model`, and offline it ran end to end with `pydantic_ai.models.test.TestModel`. It isn't added to `tests/` yet. The existing 19 tests still pass.

## Time
About 15 minutes, including the venv install. The two failed 400 attempts plus the two successful live runs were the only gateway calls.
