# Spike: LangGraph (2026-12-04)

**Status: works.** `triage/agent_langgraph.py` (111 lines; agent_raw.py is 97). A two-node `StateGraph` (model → tools → model … → END), with the same prompt, tools, `run_tool()`, `check_report()`, Trace events and return value as `agent_raw`. It is not registered in `AGENTS` yet.

Versions: langgraph 1.2.25, langchain-openai 1.8.6, langchain-core 1.9.0 (own venv `.venv-langgraph`).

## Live runs (claude/haiku via SubAPI, max_steps 15, graded with `evals/graders.grade`)
| Scenario | Category (expected) | Service | Pass | Steps | Tokens (prompt+completion) | Model latency |
|---|---|---|---|---|---|---|
| s01_db_connection_leak | bad_code_deploy (db_connection_leak) ✗ | checkout-api ✓ | **no**: category only; evidence grounded, key evidence cited | 6 | 35,343 + 5,151 | 43.4 s |
| s06_disk_full | disk_full ✓ | orders-db ✓ | **yes** | 9 | 65,771 + 7,830 | 59.9 s |

The s01 miss is a model judgement (leak vs. bad deploy; both fit v2.14.0), not a framework failure. The raw agent was not run on the same cases for comparison.
Traces: `runs/spikes/langgraph/s01_db_connection_leak.jsonl` and `runs/spikes/langgraph/s06_disk_full.jsonl`.

## Needs from DECISIONS.md
- **OpenAI-compatible base URL + emulated tool calls:** ✅ `ChatOpenAI(base_url=..., api_key=...)`. `bind_tools()` takes the existing OpenAI-format `TOOLS` dicts unchanged, and `tool_choice="required"` passes through. Parallel tool calls in one step came back fine.
- **Human approval before an action:** ✅ available (not built). `langgraph.types.interrupt()` / `Command(resume=...)` pause a node for sign-off. It needs a checkpointer such as `MemorySaver` plus a thread id. This is the framework's main draw for Week 2.
- **Model swap by config:** ✅ the model name goes to `ChatOpenAI(model=...)`, so the existing `--model` flag works.
- **Per-step tokens/latency trace:** 🟡 manual. The `usage_metadata` on each `AIMessage` gives tokens, and latency is timed by hand around `invoke`. Same `Trace.add` calls as raw. LangSmith would do it automatically but sends data to an external service.
- **Structured, validated final output:** 🟡 not used. The report is still the `submit_report` tool plus `check_report()`, because SubAPI can't combine tools and `response_format`. LangGraph adds nothing here, though pydantic `with_structured_output` exists.
- **Doesn't send rejected params:** ✅ No 400s across 15 model calls. `ChatOpenAI` sends no temperature or max_tokens unless set. I passed `max_retries=0`, which is client-side only.

## Friction
- No framework errors. One driver mistake: running the script by path gave `ModuleNotFoundError: No module named 'triage'`, fixed with `PYTHONPATH=.`.
- LangChain message types (`AIMessage.tool_calls` with args parsed to dicts, `invalid_tool_calls` for bad JSON) replace raw dicts. The args have to be re-serialised to a string for `run_tool()` and the trace.
- The LangChain client means `llm.chat()`'s 429/502 retry is not reused. The spike has no retry. Week 2 would wrap `invoke` or use a LangGraph `RetryPolicy` on the node.
- `recursion_limit` counts graph super-steps, not model calls, so it is set to `2*max_steps+5`, and the step limit is enforced in the routing functions.
- Heavy dependency footprint: langchain-core, langgraph, langsmith and others.

**Time spent:** ~4 min of wall clock (15:38 → 15:41 IST), well inside the 15-minute box. The live runs took about 1 minute.
