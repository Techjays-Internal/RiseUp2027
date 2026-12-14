"""Homemade tool registry: @tool adds a function to TOOLS and returns it unchanged."""

import inspect

TOOLS: dict[str, dict] = {}


def tool(fn):
    TOOLS[fn.__name__] = {"fn": fn, "description": (fn.__doc__ or "").strip()}
    return fn


def schemas() -> list[dict]:
    out = []
    for name, entry in TOOLS.items():
        params = inspect.signature(entry["fn"]).parameters
        props = {p: {"type": "string"} for p in params}
        out.append({
            "type": "function",
            "function": {
                "name": name,
                "description": entry["description"],
                "parameters": {"type": "object", "properties": props, "required": list(props)},
            },
        })
    return out
