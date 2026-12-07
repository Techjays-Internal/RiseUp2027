"""Agent core: the restock planner shared by the server, Telegram, the CLI and the evals.

  tools.py          ToolBox - the tools the model chooses between (declared JSON schemas + guardrails)
  raw_loop.py       hand-written agent loop (model call -> tool calls -> results -> ... max steps)
  policies.py       "models" for the raw loop: OpenAI-compatible tool calling, or a rule policy (--no-llm)
  pydantic_engine.py the same tools driven by Pydantic AI (the framework used in production)
  planner.py        entry point: plan(box, engine) -> result + trace
  inventory.py      pure inventory rules (trust, shortage, request merging, rule-based request parsing)
  catalog.py        Instamart search adapters (offline fixture, live Swiggy MCP callback)
  trace.py          per-step trace with tokens and latency
"""
