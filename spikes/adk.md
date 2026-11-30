# Spike: Google ADK (2026-12-04)

google-adk 2.16.0 + litellm 1.112.1, own venv `.venv-adk`. Agent: `triage/agent_adk.py` (129 lines; agent_raw.py is 97). Not registered in `AGENTS`.
Model: claude/haiku through SubAPI. Traces: `runs/spikes/adk/`.

## Status: partially works (0/2 submitted)
| Run | Outcome | Model calls | Tokens (prompt+completion) | Model latency |
|---|---|---|---|---|
| s01_db_connection_leak | error at step 5: **my own wrapper bug** (`TypeError: _build_tools.<locals>._call() got multiple values for argument 'name'`, read_runbook's `name` collided with `_call`'s positional `name`). Fixed afterwards; not re-run (2-run cap). | 5 | 27,521 + 4,097 | 46.9 s |
| s06_disk_full | found the right cause and service (orders-db disk full, good exact quotes). But it submitted `root_cause_category: resource_exhaustion`, which `check_report` rejected. The next model call then failed with **SubAPI 400 `Only text message content is supported.`** → status `error`, grader `pass: false`. | 3 (+1 failed) | 13,983 + 2,751 | 35.6 s |

The ADK → LiteLlm → SubAPI path worked for 8 model calls, including parallel tool calls (2–3 per step) and tool results. Per-step trace events came out in the same format as `agent_raw`.

## Against the DECISIONS.md needs
- **OpenAI-compatible base URL + emulated tool calls:** yes, via `LiteLlm(model="openai/claude/haiku", api_base=..., api_key=...)`. However, the 400 after a rejected report is unexplained. An offline stub reproduction (same sequence, scripted responses) sent valid string/null content and did **not** reproduce it. I could not see the exact failing payload; SubAPI doesn't log the body.
- **Human approval before an action:** built in. `FunctionTool(require_confirmation=True)` and `ToolContext.request_confirmation()` exist. Not built or tested.
- **Model swap by config:** yes, it's one string (`openai/<subapi model>`).
- **Per-step tokens/latency trace:** works via `before/after_model_callback` and `before/after_tool_callback`, writing to the existing `Trace`. Tokens come from `usage_metadata`. Latency is measured by hand between the two callbacks, because ADK doesn't give it.
- **Structured, validated final output:** `output_schema` exists, but it can't be used together with tools on an agent. So the report stays a `submit_report` tool plus `check_report`. ADK builds tool schemas from Python signatures; my `str` params dropped the `enum`s, so **the model never saw the category list**, which is why s06 invented `resource_exhaustion`. Fix: `Literal[...]` types. Not done.
- **Doesn't send rejected params:** confirmed on the stub. The request keys were only `messages, model, tools`, with no temperature or max_tokens. **It also sends no `tool_choice`**, so there's no `required` equivalent; a prose reply ends the run (`no_report`) instead of getting a nudge.

## Friction
- The heaviest install of the three spikes (google-adk + litellm and their deps).
- `LiteLLM:WARNING ... Failed to fetch remote model cost map from https://raw.githubusercontent.com/... upstream request timed out`. LiteLlm makes a network call at startup, which falls back to a local copy.
- Async runner (`asyncio.run` inside the sync `run()`). Ending on `submit_report` needs `tool_context.actions.skip_summarization = True` plus breaking out of the event stream.
- `max_steps` maps to `RunConfig(max_llm_calls=...)`. Going over it raises instead of returning cleanly.
- The SubAPI 400 above is unresolved.

Time: ~10 min (10:08–10:18 UTC). 2 live runs used.
