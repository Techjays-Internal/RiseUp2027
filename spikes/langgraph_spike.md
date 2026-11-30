# LangGraph spike (2026-12-04): approval-gated refund through SubAPI

**Setup:** Python 3.14.7, separate venv (not the project .venv). Installed: langgraph 1.2.25 (prebuilt 1.1.3, checkpoint 4.3.2), langchain-openai 1.8.6, langchain-core 1.9.0, openai 3.63.0, and langsmith 0.16.7, which came in transitively. The install took about 9 s.
**Dependencies:** `pip list | wc -l` gave 46, against 3 in a fresh venv (both include 2 header lines). That is 44 packages, 43 of them pulled in by `pip install langgraph langchain-openai`.

**Scenario:** C001 says "My mug set from order A1002 arrived smashed. I want my money back." One live run, 3 SubAPI calls, passed on the first try. Before it, a stub-model run that made no live calls checked the graph wiring.

| check | result |
|---|---|
| Tool calls through SubAPI | **PASS**: emulated `tool_calls` parsed into `AIMessage.tool_calls` with correct args: `lookup_order(A1002)`, then `issue_refund(A1002, 34.0, "Damaged item ... within 60-day window")` |
| Approval pause/resume | **PASS**: `interrupt()` inside the tool paused the graph. `invoke()` returned `__interrupt__` with amount 34.0, and the ledger was empty at the pause. `invoke(Command(resume={"approved": True}))` ran the refund (1 ledger entry), then the model replied |
| Step cap | `recursion_limit: 10` in the run config, applied to the first invoke and the resume |
| Self-checks | 6/6 PASS (lookup called, one pause, amount 34, ledger empty at pause, one $34 entry after, reply non-empty) |

**Approval code size:** about 9 functional lines: 3 in the tool (`interrupt(...)`, approved check, reject return), 1 to compile with `InMemorySaver`, 1 for the `thread_id` config, and 4 in the driver loop (`while "__interrupt__" in out`, read payload, decide, `invoke(Command(resume=...))`). Gotcha: on resume the tool node re-runs from the top, so side effects must come after `interrupt()`.

**Per-call latency** (timed around `MODEL.invoke`) and **tokens** (readable from both `AIMessage.usage_metadata` and `response_metadata["token_usage"]`):

| call | latency | in/out/total tokens | cached | did |
|---|---|---|---|---|
| 1 | 3.45 s | 2221 / 139 / 2360 | 0 | `lookup_order` |
| 2 | 4.95 s | 2489 / 300 / 2789 | 629 | `issue_refund` |
| 3 | 3.63 s | 2810 / 150 / 2960 | 629 | final reply |

Totals: about 12 s of model time and 8109 tokens. **Spike file:** `spikes/langgraph_spike.py` is 135 lines, 108 non-blank and non-comment, including the 6 self-checks and prints.

**What broke and what needed a workaround:** nothing failed at runtime. Precautions and quirks:
- `use_responses_api=False` is set explicitly. SubAPI returns 501 on `/v1/responses`, and langchain-openai picks the API automatically by default.
- `max_retries=0` stops a silent SDK retry from spending a call or skewing latency.
- `LANGSMITH_TRACING=false` is set because langsmith is a hard dependency that can ship traces to an outside service.
- `langgraph.prebuilt.create_react_agent` still imports, but it is deprecated in 1.x: "create_react_agent has been moved to `langchain.agents`. Please update your import to `from langchain.agents import create_agent`." The replacement needs the `langchain` package, which is not installed, so the 5-line graph (agent node, `ToolNode`, `tools_condition`) is hand-built.

**Verdict:** *Observed:* LangGraph works through SubAPI for this scenario. Tool calls, the approval pause and the resume all worked on the first live try, and per-call tokens are readable without extra work. Approval gating is its real strength: `interrupt` plus `Command(resume=...)` is about 9 lines and easy to drive from code. *Untested:* the checkpointer should carry multi-turn history per `thread_id`, but the rest of the project gains little from LangGraph. The per-turn structured emotion read has to be a separate call without tools, because SubAPI can't combine `tools` with `response_format`; whether `with_structured_output` works through SubAPI is unknown. The JSONL trace would be our own wrapper either way, since LangGraph's built-in tracing is LangSmith, an outside service. The eval runner is plain `invoke` loops, the same in any framework. Against that come 43 extra packages, two layers of abstraction (langchain-core messages plus the graph) and an API in flux. For one linear agent loop, LangGraph is a viable fallback, not the pick. Prefer Pydantic AI unless its approval or deferred-tool flow proves clearly clumsier.
