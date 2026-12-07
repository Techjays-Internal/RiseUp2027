"""Context management for long runs.

What goes where (decided in DECISIONS.md D7):
  - system prompt: the job, the procedure and the product-choice rules - short and static (~500 tokens);
  - fetched on demand through tools: the scan, the grocery list hints, the catalogue;
  - old search results are the only thing that grows with the run, so they are what gets compacted.

When the conversation grows past AGENT_CONTEXT_TOKENS (estimated), search results older than the latest
model turn are shrunk to the fields needed to act on them (spin_id, name, size, price) and only in-stock rows;
results for items already decided are reduced to a one-line stub. Nothing the model still needs is removed.
"""

import json

from pydantic_ai import RunContext

from .. import config


def estimate_tokens(obj) -> int:
    return len(json.dumps(obj, ensure_ascii=False, default=str)) // 4


def compact_search_result(content: str | dict, decided_queries: set[str]) -> str | None:
    """Return a smaller JSON string for a search_products result, or None if it cannot be compacted."""
    try:
        data = json.loads(content) if isinstance(content, str) else dict(content)
    except (TypeError, ValueError):
        return None
    if "candidates" not in data or data.get("compacted"):
        return None
    if data.get("query") in decided_queries:
        return json.dumps({"query": data.get("query"), "compacted": True,
                           "note": "item already decided - results dropped to save context"})
    rows = [{k: c.get(k) for k in ("spin_id", "name", "size", "price")} for c in data["candidates"] if c.get("in_stock")]
    return json.dumps({"query": data.get("query"), "compacted": True, "in_stock_candidates": rows[:10]},
                      ensure_ascii=False)


def compact_openai_messages(messages: list[dict], box) -> int:
    """Raw-loop version (OpenAI chat format). Compacts in place; returns estimated tokens saved."""
    budget = getattr(box, "context_tokens", None) or config.AGENT_CONTEXT_TOKENS
    before = estimate_tokens(messages)
    if before <= budget:
        return 0
    last_assistant = max(i for i, m in enumerate(messages) if m["role"] == "assistant")
    names = {}
    for m in messages:
        for tc in m.get("tool_calls") or []:
            names[tc["id"]] = (tc["function"]["name"], tc["function"].get("arguments", "{}"))
    decided = decided_queries(box)
    for i, m in enumerate(messages[:last_assistant]):
        if m["role"] == "tool" and names.get(m.get("tool_call_id"), ("",))[0] == "search_products":
            small = compact_search_result(m["content"], decided)
            if small is not None:
                m["content"] = small
    saved = before - estimate_tokens(messages)
    if saved > 0:
        box.trace.note("context_compacted", f"~{before} -> ~{before - saved} tokens (budget {budget})")
    return saved


def decided_queries(box) -> set[str]:
    """Search queries whose item is already in the cart or marked unavailable."""
    out = set()
    for need in box.needs.values():
        if need["status"] != "pending":
            out.add(need["item"]["search_query"])
    return out


def pydantic_history_processor(ctx: RunContext, messages: list) -> list:
    """Pydantic AI version: same rule, applied to ToolReturnPart contents before each model request."""
    from dataclasses import replace

    from pydantic_ai.messages import ModelRequest, ToolReturnPart

    box = ctx.deps
    budget = getattr(box, "context_tokens", None) or config.AGENT_CONTEXT_TOKENS
    before = estimate_tokens([str(m) for m in messages])
    if before <= budget:
        return messages
    decided = decided_queries(box)
    out = []
    last = len(messages) - 1
    for i, m in enumerate(messages):
        if i < last - 1 and isinstance(m, ModelRequest):
            parts = []
            for p in m.parts:
                if isinstance(p, ToolReturnPart) and p.tool_name == "search_products":
                    small = compact_search_result(p.content, decided)
                    parts.append(replace(p, content=json.loads(small)) if small else p)
                else:
                    parts.append(p)
            m = replace(m, parts=parts)
        out.append(m)
    after = estimate_tokens([str(m) for m in out])
    if after < before:
        box.trace.note("context_compacted", f"~{before} -> ~{after} tokens (budget {budget})")
    return out
