"""Rule-based names, data categories and name validation (no LLM needed)."""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

SEP = " › "
MAX_NAME = 40
POSITIONS = ("inlet", "outlet", "junction")
KINDS = ("llm", "tool", "shell", "file", "network", "handoff")

# token in a parameter / schema property / symbol name -> data category
CATEGORY_TOKENS: dict[str, str] = {
    "customer_id": "customer_id",
    "customer": "customer_id",
    "client_id": "customer_id",
    "user_id": "user_id",
    "user": "user_id",
    "account_id": "account_id",
    "email": "email",
    "phone": "phone",
    "address": "address",
    "order_id": "order_id",
    "orders": "order_history",
    "order": "order_history",
    "invoice_id": "invoice",
    "invoice": "invoice",
    "amount": "payment_amount",
    "card": "payment_card",
    "iban": "bank_account",
    "password": "credentials",
    "token": "credentials",
    "api_key": "credentials",
    "secret": "credentials",
    "ssn": "national_id",
    "ticket_id": "support_ticket",
    "ticket": "support_ticket",
    "path": "file_path",
    "content": "file_contents",
    "command": "shell_command",
    "cmd": "shell_command",
    "url": "url",
    "query": "free_text",
    "question": "free_text",
    "prompt": "free_text",
    "message": "free_text",
    "messages": "conversation",
    "body": "free_text",
}
_CAT_RE = re.compile(r"^[a-z][a-z0-9_]{1,39}$")


def tokens(text: str) -> list[str]:
    """``search_orders`` → [search_orders, search, orders]; camelCase split too."""
    snake = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", text).lower()
    parts = [p for p in re.split(r"[^a-z0-9]+", snake) if p]
    return [snake, *parts, *("_".join(parts[i : i + 2]) for i in range(len(parts) - 1))]


def rule_categories(ep: dict[str, Any]) -> list[str]:
    words: list[str] = []
    for p in ep.get("params") or []:
        words += tokens(p)
    schema = ep.get("tool_schema") or {}
    props = (
        schema.get("input_schema")
        or schema.get("parameters")
        or (schema.get("function") or {}).get("parameters")
        or {}
    ).get("properties", {})
    for p in props if isinstance(props, dict) else []:
        words += tokens(str(p))
    words += tokens(ep.get("symbol", "").rsplit(".", 1)[-1])
    out: list[str] = []
    for w in words:
        cat = CATEGORY_TOKENS.get(w)
        if cat and cat not in out:
            out.append(cat)
    return out


def clean_categories(values: Any) -> list[str]:
    out: list[str] = []
    for v in values if isinstance(values, list) else []:
        s = re.sub(r"[^a-z0-9_]+", "_", str(v).strip().lower()).strip("_")
        if _CAT_RE.match(s) and s not in out:
            out.append(s)
    return out[:8]


GENERIC_METHODS = frozenset(
    {
        "complete",
        "run",
        "step",
        "generate",
        "invoke",
        "call",
        "__call__",
        "chat",
        "ask",
        "reply",
        "areply",
        "send",
        "execute",
        "predict",
        "query",
        "request",
        "post",
        "get",
    }
)


def snake(name: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


def action_for(ep: dict[str, Any]) -> str:
    symbol = ep.get("symbol") or ""
    if symbol.startswith("mcp:"):
        return f"{symbol[4:]} mcp"
    if symbol == "<module>":
        return PurePosixPath(ep.get("file") or "module").stem
    parts = symbol.split(".")
    if len(parts) > 1 and parts[-1] in GENERIC_METHODS:
        return f"{snake(parts[-2])}.{parts[-1]}"
    return parts[-1]


def fit(agent: str, action: str) -> str:
    """``agent › action`` within 40 characters (agent shortened first, then action)."""
    room = MAX_NAME - len(SEP)
    action = action[: max(8, room - 3)]
    agent = agent[: max(3, room - len(action))]
    return f"{agent}{SEP}{action}"[:MAX_NAME]


def rule_name(agent: str, ep: dict[str, Any]) -> str:
    return fit(agent, action_for(ep))


def rule_description(ep: dict[str, Any]) -> str:
    doc = (ep.get("docstring") or "").strip().splitlines()
    if doc:
        return doc[0][:120]
    what = {
        "llm": "Model call",
        "tool": "Tool",
        "shell": "Shell command",
        "file": "File access",
        "network": "Outbound HTTP call",
        "handoff": "Agent handoff",
    }.get(ep["kind"], "Endpoint")
    return f"{what} in {ep['file']} ({ep['symbol']})"[:120]


def valid_name(name: Any) -> bool:
    if not isinstance(name, str) or len(name) > MAX_NAME or name.count("›") != 1:
        return False
    agent, sep, action = name.partition(SEP)
    return bool(sep) and bool(agent.strip()) and bool(action.strip()) and name == name.strip()


def make_unique(names: list[str]) -> list[str]:
    """Second and later duplicates get ``" 2"``, ``" 3"``... (kept within 40 chars)."""
    seen: set[str] = set()
    out = []
    for n in names:
        candidate, i = n, 2
        while candidate in seen:
            suffix = f" {i}"
            candidate = n[: MAX_NAME - len(suffix)].rstrip() + suffix
            i += 1
        seen.add(candidate)
        out.append(candidate)
    return out
