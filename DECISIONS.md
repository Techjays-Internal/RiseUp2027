# Decisions

## Why an agent
- Shoppers describe needs ("gift for my brother who games, under $60"), not keywords.
- Answers need live store data (catalog, cart, orders), and the number of steps changes per request.
- Follow-ups need memory ("add the first one"), and some steps change things (cart, checkout).
- So it's a loop: decide → call a tool → read the result → decide again. One LLM call can't do that.

## Framework: LangGraph
- Shortlist: LangGraph, CrewAI, PydanticAI.
- LangGraph: explicit router → specialist graph, built-in ReAct agent, per-chat memory, `interrupt` for "confirm before checkout", callbacks for tracing.
- CrewAI: fast to set up, but too implicit for a store where tool order and checkout control matter.
- PydanticAI: typed tools, validated outputs and a native MCP client; but chat history is passed by hand each turn, and router → specialist graphs with checkpointed state are less mature than LangGraph's.
- Hands-on: the raw loop ([`raw_loop/`](raw_loop/agent.py)) against LangGraph ([`app/agent.py`](app/agent.py)). CrewAI and PydanticAI were compared on paper.

## Raw loop first ([`raw_loop/`](raw_loop/agent.py))
- Same app in ~250 lines, no framework. Fine on the happy path.
- By hand: tool schemas, tool_call ids, step counter, trace spans, memory.
- Missing: pause/resume for checkout, memory that survives restarts, safe concurrent turns, history trimming.
- LangGraph covers all of it, so main stays on it.

## What sets it apart
- **MCP server for the store**: 12 tools behind one MCP endpoint. Any store plugs in by swapping `store.py`.
- **MCP Apps for the UI**: product grid, comparison, cart and order tracker are `ui://` resources rendered in sandboxed iframes. Card buttons call app-visible tools directly, with no LLM; `checkout` stays model-only.
- **Prompt caching**: one `.txt` prompt per agent in `prompts/`, ordered stable → volatile. One switch (`LLM_PROVIDER`) moves to Anthropic (`cache_control`) or OpenAI (automatic caching with a per-agent cache key). Cache reads show in the trace.
- **Full tracing**: every turn on the trace page (graph replay, live architecture overview, MCP App render steps, card clicks), in the CLI, as JSON, and as the same run in LangSmith.
- **Guards**: 12-step limit with a polite fallback; cart, orders and returns views skip the LLM.
- **Offline evals**: 15 cases with rule-based checks, 15/15.
- **Models**: Haiku routes, Sonnet runs the specialists (Claude through subAPI). Keyword search over 2,000 real Amazon products; no embeddings available.

## Reflection
- **Went well**: the graph reads like the design; memory came free; callbacks gave a full trace without touching agent code; MCP Apps made rich cards with no custom widgets.
- **Difficult**: LangGraph's internal runs clutter traces; `recursion_limit` counts graph steps, not tool calls; MCP tools need an extra LangChain wrapper; the MCP Apps host (handshake, sandbox, sizing) was fiddly.
- **To improve**: ~12 s per turn (gateway latency, router is the slowest step); memory is lost on restart; one shared demo cart; search ranks accessories above products.

## Next week (harness)
- Confirm before checkout (LangGraph `interrupt`).
- Validate tool arguments; add retries and timeouts.
- Prompt-injection tests and guards.
- Token and cost budget per chat.
- Trim long conversations.
- Router falls back to "general" silently, and it's the slowest step.
- Better search ranking (accessories still outrank products).
- Cart per user, not one shared demo cart.
