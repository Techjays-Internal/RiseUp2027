# Framework choice for Telltale's agent (the scanner)

Telltale's own agent is the **scanner**: [`scanner/src/telltale_scanner/graph.py`](../../scanner/src/telltale_scanner/graph.py),
a LangGraph state graph (snapshot → 8 discovery agents in parallel → aggregate → name → plan →
patch ⇄ verify → write). Its LLM steps call Claude Code headless through
[`core/src/telltale_core/llm.py`](../../core/src/telltale_core/llm.py) (D-07). The framework
was chosen on 2026-12-05 (DECISIONS.md, first table: "LangGraph for the scanner"). This page
re-checks that choice with the RiseUp week-1 method: shortlist 3, spike the top 2, decide, reflect.

## What the scanner needs

| # | Need | Where it shows up |
|---|---|---|
| N1 | **The code decides the order, not the model.** Discovery is rules; the LLM only names endpoints and classifies leftovers | `build_graph`: fixed edges plus 3 conditional edges |
| N2 | **A bounded fix loop** with tool feedback: patch → verify (tests, smoke run, spans arrive) → patch again, at most 3 times | `_after_verify`, `MAX_ATTEMPTS = 3` |
| N3 | **Parallel fan-out and merge**: 8 discovery agents on one snapshot | `findings: Annotated[dict, _merge_dicts]` |
| N4 | **Checkpoint and resume** a crashed scan | `SqliteSaver`, `resume_scan` |
| N5 | **Local and offline**: `make demo` from a fresh clone, no API key, no extra server | replay demo; rules-only naming |
| N6 | **Traceable by Telltale itself**: every node and LLM call as a span | `init_self_tracing()`, `telltale_core.llm` spans |
| N7 | **A session ID** for the run | LangGraph `thread_id` = `scan_id`, session source `langgraph.thread_id` |
| N8 | Any model: Claude Code headless by default, LiteLLM otherwise | `models.scanner` |

## Shortlist

| Need | LangGraph | Claude Agent SDK | Plain Python (or Temporal) |
|---|---|---|---|
| N1 code decides the order | ✔ explicit graph | ✗ the model drives the tool loop; order is a prompt, not code | ✔ it's just code |
| N2 bounded fix loop | ✔ conditional edge + counter | ~ `max_turns` bounds the whole run, not one loop | ✔ a `for` loop (spike 1) |
| N3 parallel fan-out + merge | ✔ edges + reducers | ~ subagents, model-scheduled | ~ threads + locks by hand; Temporal: ✔ activities |
| N4 checkpoint / resume | ✔ SQLite checkpointer, about 20 lines | ~ resumes the conversation, not our state | ✗ by hand; Temporal: ✔ durable, its main strength |
| N5 local, offline, no server | ✔ a library | ~ local, but each run is a Claude session (login, cost); no scripted offline model | ✔; Temporal: ✗ needs a Temporal server |
| N6 traced by Telltale | ✔ OpenInference LangChain instrumentor: a span per node, no code | ~ through Claude Code OTel and hooks (Telltale's M11 bridge) | ✗ by hand (spike 1: our own trace) |
| N7 session ID | ✔ `thread_id` | ✔ session ID | ✗ by hand |
| N8 any model | ✔ nodes call `telltale_core.llm` | ✗ Claude only | ✔ |

## Spikes (time-boxed to 2 hours each; both took less)

Both spikes solve the same small task, the scanner's naming step for one file, with the same 2
tools and the same scripted model, and write identical trace records (a test checks this:
`test_W01_T02_spike_langgraph_matches_the_raw_loop`).

1. **Plain Python raw loop:** [`examples/raw_loop/raw_loop.py`](../../examples/raw_loop/raw_loop.py),
   215 lines. Runs offline and live (Claude Code Haiku: 6 steps, $0.020). What was tedious:
   [`RAW_LOOP.md`](RAW_LOOP.md). In short: history re-sent on every call, two copies of state,
   no resume, a home-made tool protocol, per-error hints, hand-rolled retries, no streaming,
   our own trace.
2. **LangGraph:** [`examples/raw_loop/spike_langgraph.py`](../../examples/raw_loop/spike_langgraph.py),
   107 lines reusing the same tools. State is a `TypedDict` with a reducer, the loop is 2
   nodes and a conditional edge, a checkpointer is one argument, and max steps is
   `recursion_limit`.

The Claude Agent SDK was not spiked. It fails N1, N5 and N8 on paper: the model would choose
the order of the scanner's steps, and every run, including the free replay demo, would need a
Claude session.

## Decision

**Keep LangGraph for the scanner** (confirms the 2026-12-05 decision).

- It is the only option on the shortlist that meets all 8 needs without extra infrastructure.
- Plain Python meets N1, N2, N5 and N8, but N3, N4, N6 and N7 would be hand-written. Spike 1
  showed how much of that is plumbing.
- Temporal would fix N4 best, but it needs a server, which breaks N5.
- The Claude Agent SDK suits an open-ended agent; the scanner is a fixed pipeline with a few
  LLM steps.

**Trade-offs accepted:**

- the `langgraph` and `langchain-core` dependencies;
- state must be JSON-able, so live helpers sit in a separate `ScanContext` that is rebuilt on
  resume;
- the framework quirks listed in the reflection below.

## Reflection: what LangGraph made easy and what got in the way

**Easy:**

- **Resume.** `SqliteSaver` plus `graph.invoke(None, thread_id)` is the whole of
  `resume_scan`. A crash mid-scan continues from the last node.
- **Parallel discovery.** 8 agents fan out from `snapshot` with one edge each. The merge is a
  reducer on the state key (`Annotated[..., _merge_dicts]`, `operator.add`), not threads and
  locks in our code.
- **The fix loop.** patch ⇄ verify is one conditional edge (`_after_verify`) and a counter in
  state.
- **Tracing for free.** `telltale.init()` turns on the OpenInference LangChain instrumentor,
  and every node becomes a span with its input, output and timing. The trace in the README
  came from the scanner with no tracing code in `graph.py`.
- **Sessions.** `thread_id` is both the checkpoint key and Telltale's session ID.

**In the way:**

- **The step limit counts node runs, not steps, and raises.** In the spike, max steps had to
  be `recursion_limit = 2 × steps` (model + tool nodes). Hitting it raises
  `GraphRecursionError`, and the final state is only in the checkpointer. In the raw loop this
  was a `for` loop.
- **State must be serialisable.** The source index, the LLM runner and the name cache can't
  live in the state, so `ScanContext` holds them outside it, with a lock, because parallel
  nodes run in threads. The SQLite connection also needs `check_same_thread=False`.
- **Live progress needed a workaround.** To stream node starts and ends to the demo page
  without changing the scanner, M13 injected a LangChain callback through
  `register_configure_hook` and a context variable (DECISIONS.md M13-D2).
- **Framework spans are noisy.** Routing functions show up as spans (`_after_name` in the
  trace), and graph, node and chain spans had to be excluded from Telltale's "unfitted pipe"
  detection, or each run would show about 7 false pipes (M01-D9).
- **Indirection.** Behaviour is spread over node functions, edge functions and reducers. The
  raw loop was easier to read top to bottom.
