# Raw agent loop (no framework)

A small hand-written agent loop for the scanner's **naming** task, written to see what an agent
framework saves (RiseUp week 1). It is an example, not part of the product: Telltale's real
agent is the scanner's LangGraph graph (`scanner/src/telltale_scanner/graph.py`).

```
model call ──▶ {"tool", "args"} ──▶ tool runs ──▶ result appended to history ──▶ model call …
                                                    stop: "finish" accepted | max steps | model error
```

| File | What |
|---|---|
| `raw_loop.py` | the loop (about 200 lines with docstrings): 2 real tools, max steps, retries, a JSON-lines trace |
| `spike_langgraph.py` | the same loop as a LangGraph `StateGraph` (the framework spike) |
| `show_trace.py` | prints a trace step by step; reads this loop's trace or a scanner self-trace span file |
| `traces/live-claude-code-haiku.jsonl` | a real live run through Claude Code headless (2026-12-14, $0.020) |
| `tests/test_raw_loop.py` | `make test M=W01` |

**Tools.** `list_endpoints {path}` parses one Python file (stdlib `ast`) and lists functions that
call a model, a shell, a file or the network. `propose_name {symbol, name}` checks one name against
the scanner's rules (`<agent> › <action>`, at most 40 characters, unique). `finish {}` is accepted
only when every listed endpoint has a valid name. A tool never raises into the loop: every failure
goes back to the model as `{"error", "hint"}`, for example
`{"error": "no file tools.py", "hint": "files with that name: ['devbot/tools.py']"}`.

## Run it

Offline, with the scripted model (no login, no cost). From the repo root:

<!-- readme-check: run -->
```bash
uv run python examples/raw_loop/raw_loop.py                                  # names devbot/tools.py in fixtures/repos/shell_agent
uv run python examples/raw_loop/raw_loop.py --script typo                    # a wrong path first: the tool error carries the fix
uv run python examples/raw_loop/raw_loop.py --script loop --max-steps 3      # never finishes: stops at max steps, exit 1
uv run python examples/raw_loop/spike_langgraph.py                           # the LangGraph version, same trace
```

Live, through Claude Code headless (`telltale_core.llm`, D-07; needs `claude` logged in). Each
call is capped by `--budget-usd`; the recorded run cost $0.020 in 6 steps:

<!-- readme-check: skip (needs a Claude Code login; costs about $0.02) -->
```bash
uv run python examples/raw_loop/raw_loop.py --model claude-code/haiku --max-steps 6 --trace /tmp/raw.jsonl
uv run python examples/raw_loop/show_trace.py /tmp/raw.jsonl
```

Add `TELLTALE__SDK__EXPORTER=file TELLTALE__SDK__EXPORT_PATH=/tmp/spans.jsonl` to the live run to
also get Telltale's own `chat claude-code/haiku` spans (tokens, cost, latency) for each model call.

## The trace

One JSON object per event: `model_call` (reply, latency, tokens in/out and cost when the backend
reports them, `null` offline), `tool_call` (tool, args, result, latency) and `stop` (reason
`done`, `max_steps` or `model_error`). The recorded live run, through `show_trace.py`:

```
step 1 model    2561.3 ms  tokens 1578/190  $0.0005  -> {"args": {"path": "devbot/tools.py"}, "tool": "list_endpoints"}
step 1 tool        1.6 ms  list_endpoints: {"endpoints": [{"symbol": "run_command", "line": 9, "kinds": ["shell"]}, {"symb…
step 2 model    4043.5 ms  tokens 1784/617  $0.0009  -> {"args": {"symbol": "write_file", "name": "shell-agent › write file"}…
step 2 tool        0.0 ms  propose_name: {"ok": true, "symbol": "write_file", "name": "shell-agent › write file"}
step 3 model    7682.3 ms  tokens 54527/1080  $0.0114  -> {"args": {"names": {"run_command": "shell-agent › run command", "read…
step 3 tool        0.0 ms  finish: {"error": "unnamed: ['run_command', 'read_file']", "hint": "name them"}
step 4 model    3747.4 ms  tokens 2043/443  $0.0008  -> {"args": {"symbol": "run_command", "name": "shell-agent › run command…
…
step 6 stop   done
```

At step 3 the model tried to finish with names it had not proposed; the tool's error told it
which ones, and it recovered. What writing this by hand was like: [`docs/agent/RAW_LOOP.md`](../../docs/agent/RAW_LOOP.md).
