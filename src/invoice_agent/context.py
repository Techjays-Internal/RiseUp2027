"""Keep the model's context under a budget on long runs.

The run state and the trace keep every message in full. What the model *sees* is a view: when
the estimated size passes the budget, older tool results are shortened to the fields the policy
needs, then cut. Never shortened: the system prompt, the task, the invoice text (the decision must
quote its figures exactly) and the most recent tool results.
"""

from __future__ import annotations

import json

from langchain_core.messages import AIMessage, AnyMessage, ToolMessage

CHARS_PER_TOKEN = 3.5   # rule of thumb for English + JSON; an estimate, not a tokenizer
CUT_AT = 400            # last resort: characters kept of an older result


def estimate_tokens(messages: list[AnyMessage], tool_schemas: list[dict] | None = None) -> int:
    chars = len(json.dumps(tool_schemas)) if tool_schemas else 0
    for m in messages:
        chars += len(m.content if isinstance(m.content, str) else json.dumps(m.content))
        if isinstance(m, AIMessage):
            chars += sum(len(json.dumps(c.get("args", {}))) + len(c.get("name", "")) for c in m.tool_calls)
    return round(chars / CHARS_PER_TOKEN)


def _brief(name: str, content: str) -> str:
    """The decision-relevant fields of an older tool result."""
    try:
        data = json.loads(content)
    except ValueError:
        return content[:CUT_AT]
    if not isinstance(data, dict) or "error" in data:
        return json.dumps(data)[:CUT_AT]
    if name == "lookup_vendor":
        data = {"found": data.get("found"), "matches": [
            {k: m.get(k) for k in ("vendor_id", "name", "tax_id", "status", "open_purchase_orders",
                                   "duplicate_invoices") if k in m} for m in data.get("matches", [])]}
    elif name == "get_purchase_order" and data.get("found"):
        data = {k: data.get(k) for k in ("found", "po_number", "vendor_id", "status")} | {
            "lines": [{k: l.get(k) for k in ("sku", "qty_ordered", "unit_price", "qty_received")}
                      for l in data.get("lines", [])]}
    return json.dumps({**data, "note": "shortened; full result in the trace"})


def fit(messages: list[AnyMessage], budget_tokens: int, tool_schemas: list[dict] | None = None,
        keep_recent: int = 2) -> tuple[list[AnyMessage], dict | None]:
    """The view of `messages` to send to the model, and a report if anything was shortened."""
    before = estimate_tokens(messages, tool_schemas)
    if before <= budget_tokens:
        return messages, None
    names = {c["id"]: c["name"] for m in messages if isinstance(m, AIMessage) for c in m.tool_calls}
    tool_idx = [i for i, m in enumerate(messages) if isinstance(m, ToolMessage)]
    protected = set(tool_idx[-keep_recent:]) if keep_recent else set()
    protected |= {i for i in tool_idx if names.get(messages[i].tool_call_id) == "read_invoice"}
    older = [i for i in tool_idx if i not in protected]

    view = list(messages)
    shortened = 0
    for stage in ("brief", "cut"):
        for i in older:
            if estimate_tokens(view, tool_schemas) <= budget_tokens:
                break
            m = view[i]
            text = (_brief(names.get(m.tool_call_id, ""), m.content) if stage == "brief"
                    else m.content[:CUT_AT] + " …[cut; full result in the trace]")
            if len(text) < len(m.content):
                view[i] = ToolMessage(content=text, tool_call_id=m.tool_call_id, id=m.id)
                shortened += stage == "brief"
    after = estimate_tokens(view, tool_schemas)
    return view, {"est_tokens_before": before, "est_tokens_after": after, "budget": budget_tokens,
                  "shortened_results": shortened, "over_budget": after > budget_tokens}
