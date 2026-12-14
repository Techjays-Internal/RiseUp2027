"""Note tools (in-memory) and their Anthropic tool schemas."""

NOTES: list[str] = []


def take_note(text: str) -> str:
    """Append a note to the in-memory list."""
    NOTES.append(text)
    return f"saved note #{len(NOTES)}"


def search_notes(query: str) -> list[str]:
    """Return notes that contain the query (case-insensitive)."""
    return [n for n in NOTES if query.lower() in n.lower()]


def _schema(name: str, desc: str, arg: str) -> dict:
    return {
        "name": name,
        "description": desc,
        "input_schema": {
            "type": "object",
            "properties": {arg: {"type": "string"}},
            "required": [arg],
        },
    }


TOOLS = [
    _schema("take_note", "Save a note", "text"),
    _schema("search_notes", "Search saved notes", "query"),
]
TOOL_FUNCS = {"take_note": take_note, "search_notes": search_notes}
