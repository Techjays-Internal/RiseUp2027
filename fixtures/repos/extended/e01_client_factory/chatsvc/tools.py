"""Tool exposed to the model: summarise the stored thread."""


def summarize_thread(messages: list[dict], limit: int = 5) -> str:
    """Summarise the last `limit` messages of a thread."""
    recent = messages[-limit:] if limit > 0 else []
    lines = [f"{m['role']}: {m['content'][:80]}" for m in recent]
    return f"{len(messages)} messages; recent -> " + " | ".join(lines)


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "summarize_thread",
            "description": "Summarise the most recent messages of this conversation",
            "parameters": {
                "type": "object",
                "properties": {"limit": {"type": "integer"}},
            },
        },
    }
]
