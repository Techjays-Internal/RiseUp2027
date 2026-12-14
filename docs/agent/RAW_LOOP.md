# What was tedious in a hand-written agent loop

RiseUp week 1 asks for a raw agent loop with no framework before choosing one. Ours is
[`examples/raw_loop/raw_loop.py`](../../examples/raw_loop/raw_loop.py): the scanner's naming
task (list the endpoints in one file, give each an `agent › action` name), with 2 real tools,
a max-steps limit, hand-written retries and a JSON-lines trace. Written on 2026-12-14; it was
run offline with a scripted model and once live through Claude Code headless (Haiku, 6 steps,
$0.020, trace in [`examples/raw_loop/traces/`](../../examples/raw_loop/traces/live-claude-code-haiku.jsonl)).

Size: `raw_loop.py` is 215 lines with docstrings. About 60 of them are the tools; the rest is
loop plumbing that a framework would give us. The LangGraph spike of the same loop
([`spike_langgraph.py`](../../examples/raw_loop/spike_langgraph.py)) reuses the tools and needs
107 lines, most of it the trace records we kept identical for comparison.

## State

- **The whole history is re-sent on every call.** `claude -p` is called with
  `--no-session-persistence` (D-07: no project files, no tools, no saved session), so each
  model call is stateless and the loop pastes the history into the prompt itself. The prompt
  grows every step. In the live run the non-cached input went 1,578 → 1,784 → 2,043 → 2,269
  tokens over steps 1, 2, 4 and 6. Steps 3 and 5 reported 54,527 and 29,006 input tokens.
  `telltale_core.llm` adds cache-creation and cache-read tokens to `input_tokens`, so those two
  spikes most likely come from prompt caching inside Claude Code. Step 3 alone was 56% of the
  run's cost ($0.0114 of $0.020).
- **Two copies of state, kept in step by hand.** The tools need `endpoints` and `names`, and
  the model needs `history`. Both are plain dicts in `run()`, and nothing stops them from
  disagreeing. The live run showed this: at step 3 the model sent `finish` with a `names` map
  it had never proposed. The tool's state had only one name, so `finish` was refused.
- **No resume.** If the process dies at step 5, the run is lost. The scanner gets resume from
  LangGraph's SQLite checkpointer (`resume_scan` in `scanner/src/telltale_scanner/graph.py`,
  about 20 lines).

## Tool schemas

- **No native tool calling.** With `--tools ""` Claude Code headless has no tools, so the loop
  defines its own protocol: reply `{"tool": ..., "args": {...}}`, enforced by `--json-schema`.
  The schema can only say `args` is an object. Per-tool arguments are checked by hand (a
  `KeyError` becomes `missing argument 'path'`). The tool list is written twice: once in the
  system prompt for the model and once in the `run_tool` dispatch.
- **Schema gaps cost a step.** The step-3 `finish` with extra `names` was valid against the
  schema and wrong for the tool. One model call (the most expensive one) went to discovering
  that.

## Errors

- **Every failure has to become a message.** `run_tool` wraps each tool, turns `ToolError`,
  missing arguments and any other exception into `{"error", "hint"}`, and never raises into the
  loop. Each hint is written per error: the wrong-path case lists the files with that name
  (`files with that name: ['devbot/tools.py']`). The tests cover 8 failure kinds
  (`W01-T02-B1`). The scripted `typo` run shows the path: a wrong path first, an error that
  names the file that exists, then the right call and a finish in 6 steps.
- **Model errors are a different path.** A failed model call stops the run (`model_error`)
  rather than going back to the model, so there are two error routes to keep apart.

## Retries and limits

- **Retries are hand-rolled.** 3 attempts with 1 s and 2 s sleeps, only on `LLMTimeout` and
  `LLMCallFailed`. There is no jitter, no cap on total retry time and no cost cap per run, only
  per call (`--max-budget-usd`). The scanner's `LLMRunner` (`naming/budget.py`) has a per-scan
  budget. H03-T02 adds backoff with jitter and caps to `telltale_core.llm` itself.
- **Max steps is the easy part.** A `for` loop and a final `stop` record. LangGraph makes this
  harder (see the reflection in [`FRAMEWORK.md`](FRAMEWORK.md)).

## Streaming

- **There is none.** `claude -p --output-format json` returns once, at the end. Live model
  steps took 2.6 to 7.7 s, with nothing to show in between, and a step appears in the trace
  only when it ends. Streaming would mean `--output-format stream-json` and parsing partial
  events by hand.

## Tracing

- **The trace is ours to write.** About 10 lines build the `model_call`, `tool_call` and
  `stop` records with latency, tokens and cost. Telltale's own spans for the model calls come
  free: `telltale.init()` plus `telltale_core.llm` emit one `chat claude-code/haiku` span per
  call with tokens, cost and latency. For the scanner, LangGraph adds a span per node through
  the OpenInference LangChain instrumentor, with no tracing code in the graph (see
  [Seeing a run's trace](../../README.md#seeing-a-runs-trace)).

## What we kept from the exercise

- Tool errors go back to the model as `{"error", "hint"}` messages, never as stack traces.
  For the scanner's own LLM calls this is H03-T02 (typed errors, one repair retry with the
  validation error).
- Every step is in a trace with latency, tokens and cost. For the scanner this comes from its
  self-trace (see the README).
- A hard step cap, with the stop reason in the trace. The scanner's fix loop already stops
  after `MAX_ATTEMPTS` (3); H03-T04 adds a per-run step cap and a cost cap.
