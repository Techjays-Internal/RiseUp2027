# Framework spikes (Week 1, Wednesday)

Throwaway code. Each spike re-implements `discovery/raw_loop.run_research` with the framework's own
tool calling: the `web_search` tool only, through subAPI (`claude/sonnet`), with a step cap and a
JSON findings answer. Timebox: ≤ 2 h each.

Run: `uv run --group spikes python spikes/<name>_spike.py`

| Spike | File | Result |
|---|---|---|
| LangGraph | `langgraph_spike.py` | see DECISIONS.md |
| PydanticAI | `pydanticai_spike.py` | see DECISIONS.md |

Shortlisted but not spiked: the OpenAI Agents SDK (it defaults to the Responses API, which subAPI returns 501 for).
