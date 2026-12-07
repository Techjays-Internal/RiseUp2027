# Notes: hand-rolling the agent loop (raw_agent.py, no framework)

The loop is about 100 lines on the OpenAI SDK, talking to subAPI. What was tedious or fiddly:

- **Echoing the assistant turn.** Before the tool results, the assistant message has to go back into `messages` with
  every `tool_calls[i]` rebuilt as a plain dict (`id`, `type`, `function.name`, `function.arguments`). The SDK's
  response objects are not the request format. `model_dump()` adds extra `None` fields (`refusal`, `audio`,
  `function_call`), so I built the dict by hand. I send `content: ""` rather than `None` to be safe with the
  emulated tool calling.
- **One tool message per tool_call_id.** Every call in a turn needs a `{"role": "tool", "tool_call_id": ...}` reply,
  in order, or the next request is invalid. This means we check `session.done` only after *all* calls in the turn
  have run, not straight after `submit_options`.
- **Parallel calls really happen.** On the live S01 run, step 2 returned three `try_fix` calls in one turn: a 385 mm
  drop, a resize plus drop, and a web opening. The first two verified. The geometry rejected the opening
  (`opening_not_allowed`). The loop has to handle lists from the start.
- **Arguments are a JSON string, not a dict.** `function.arguments` must be parsed, and bad JSON has to come back to
  the model as a tool error, not a crash. `tools.call` does that. I parse a second time only so the trace stores a
  dict. `tools.py` also accepts `edits`/`options` passed as nested JSON strings, because emulated tool calling can
  produce them.
- **Tool schemas are hand-written JSON.** In `tools.py` that is about 40 lines, and nothing checks they match the
  Python signatures. The edit-object schema appears twice (in `try_fix` and in each `submit_options` option). A
  framework would generate these from type hints.
- **Retries are ours.** The client has `max_retries=0`, so the 429 handling is our own: catch
  `openai.RateLimitError`, read `ex.response.headers["retry-after"]` (it could also be an HTTP date, so fall back to a
  default and cap it at 60 s), count attempts (at most 2 retries), then re-raise. Every other `OpenAIError`
  (connection, timeout, 400) becomes `stopped_reason="error"`. The sleep counts toward that step's traced latency.
- **Four exits, four bookkeeping paths.** `submitted`, `max_steps`, `no_submission` and `error` each return
  `(reason, steps, error)`. I hit an off-by-one: on an API error I first returned the attempted step number, so
  `steps=1` while `model_calls=0`. It now returns completed model calls.
- **Nudging needs care with turn order.** A plain-text reply must be appended as an assistant message *before* the
  `"Call submit_options to finish."` user message. Otherwise two user turns land back to back. One `nudged` flag
  covers "nudge once, stop on the second".
- **Token accounting is manual and grows fast.** `response.usage` can be `None` behind a gateway, so every read is
  guarded. The full history is re-sent each turn, so prompt tokens climb every step: 3054 → 4002 → 4952. On that run,
  input was 12008 tokens against 1370 output (about 9:1). Cost grows roughly with steps², and nothing is cached.
- **No streaming.** Each model call is 3–6 s of silence, and the CLI prints a line only after the call returns.
  Streaming tool calls would mean putting `tool_calls` deltas back together by index, so I skipped it.
- **Testing needed a fake client.** Checking the stop conditions without spending live calls took about 70 lines of
  throwaway scaffolding: `SimpleNamespace` stand-ins for `choices[0].message.tool_calls[i].function`, plus a real
  `httpx.Response` to build a `RateLimitError`. All nine cases passed: submitted, nudge then submit, no_submission,
  max_steps, 429 then ok, three 429s, connection error, bad JSON args, and a rejected submit.
- **On the plus side, everything is visible.** The whole conversation is one plain list you can print, and there is no
  hidden state or callback order to learn. A bug is always in about 100 lines you wrote yourself.

## Live run numbers (subAPI, model `claude`)

| Run | Steps | Model / tool calls | Tokens in / out | Wall time | Result |
|---|---|---|---|---|---|
| `20261210-124242-S01-raw-89cee5` (raw) | 3 | 3 / 5 | 12008 / 1370 | 15.0 s | fixed, 2 verified options (drop 385 mm; 950x250 plus drop 235 mm) |
| `20261210-124149-S01-graph-5a6901` (graph, for reference) | 4 | 4 / 4 | 15397 / 1053 | 15.3 s | fixed, 1 option (drop 385 mm) |

Per-step model latency on the raw run was 2822 ms, 5946 ms and 6167 ms. Each tool call took 0 ms. The model is
essentially all of the wall time. There is one sample per mode, so this is not a benchmark: the raw run was shorter
only because the model batched three `try_fix` calls into one turn.
`luna apply ... --option 1` re-verified the option on a fresh scene, asked for confirmation and wrote
`runs/<run_id>.applied.json`, with no clashes left. Answering `n` (or sending EOF) aborted and changed nothing.
