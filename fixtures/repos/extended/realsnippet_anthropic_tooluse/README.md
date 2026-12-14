# anthropic-tooluse

The anthropic-sdk-python tool-use example (a `get_weather` tool, a first `messages.create`
call that returns a `tool_use` block, and a second call carrying the `tool_result`), wrapped in
a function, with the tool implemented as a local stub.

## Provenance / license

- Source: anthropic-sdk-python — README ("Usage") and the tool-use example in `examples/`
  — https://github.com/anthropics/anthropic-sdk-python
- Upstream license: MIT (https://github.com/anthropics/anthropic-sdk-python/blob/main/LICENSE).
- What was adapted (not a verbatim copy): the `Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))`
  client, the `get_weather` tool definition with an `input_schema` taking `location`, and the
  two-call flow (first call with `tools=`, then a second call appending the assistant turn and a
  `tool_result` block) follow the upstream examples. The calls were moved into `ask_weather`, the
  hard-coded tool result was replaced by a local `get_weather` stub in `weatherbot/tools.py`, the
  model name was made overridable with `WEATHERBOT_MODEL`, and the offline test was added.
- The rest of this repo was written for Telltale's eval (M14); license: same as Telltale.
