"""Tool definitions sent to Claude and the dispatcher over a Workspace."""

from __future__ import annotations

import json
import time

from .sources import ToolError, Workspace

_SOURCE = {"type": "string", "description": "Source name from list_sources, or 'scratch' for saved results."}

LIST_SOURCES = {
    "name": "list_sources",
    "description": "List the connected data sources with their kind (sql or files) and their tables or files.",
    "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    "strict": True,
}
LIST_OBJECTS = {
    "name": "list_objects",
    "description": "List the tables (or files) in one source with their row counts.",
    "input_schema": {"type": "object", "properties": {"source": _SOURCE}, "required": ["source"],
                     "additionalProperties": False},
    "strict": True,
}
DESCRIBE = {
    "name": "describe_object",
    "description": "Show one table's or file's columns, types, keys, row count and three sample rows.",
    "input_schema": {
        "type": "object",
        "properties": {"source": _SOURCE, "object": {"type": "string", "description": "Table or file name."}},
        "required": ["source", "object"],
        "additionalProperties": False,
    },
    "strict": True,
}
RUN_QUERY = {
    "name": "run_query",
    "description": (
        "Run one read-only SELECT in a source and get up to 50 rows back. "
        "A sql source runs its own dialect (e.g. SQLite). File sources and saved results all live in one "
        "DuckDB: name tables as <source>.<object> and saved results as scratch.<name>; a query sent to any "
        "of them can join them all. To join a sql source with anything else, first run a query on the sql "
        "source with save_as (keeps the full result, up to 100,000 rows, as scratch.<save_as>), then join "
        "in DuckDB. Aggregate in SQL instead of fetching raw rows."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "source": _SOURCE,
            "query": {"type": "string", "description": "One SELECT (or WITH ... SELECT) statement."},
            "save_as": {"type": ["string", "null"],
                        "description": "Name to keep the full result under in scratch, or null."},
        },
        "required": ["source", "query", "save_as"],
        "additionalProperties": False,
    },
    "strict": True,
}
SAVE_PROFILE = {
    "name": "save_profile",
    "description": "Save the data profile (Markdown). Replaces any earlier profile. Call once, at the end.",
    "input_schema": {
        "type": "object",
        "properties": {"markdown": {"type": "string", "description": "The complete profile in Markdown."}},
        "required": ["markdown"],
        "additionalProperties": False,
    },
    "strict": True,
}

ANSWER_TOOLS = [LIST_SOURCES, LIST_OBJECTS, DESCRIBE, RUN_QUERY]
ONBOARD_TOOLS = ANSWER_TOOLS + [SAVE_PROFILE]


def _save_profile(ws: Workspace, markdown: str) -> dict:
    if ws.profile_path is None:
        raise ToolError("This workspace has no profile path configured.")
    ws.profile_path.parent.mkdir(parents=True, exist_ok=True)
    ws.profile_path.write_text(markdown)
    return {"saved": str(ws.profile_path.name), "characters": len(markdown)}


_HANDLERS = {
    "list_sources": lambda ws, a: ws.list_sources(),
    "list_objects": lambda ws, a: ws.list_objects(a["source"]),
    "describe_object": lambda ws, a: ws.describe(a["source"], a["object"]),
    "run_query": lambda ws, a: ws.run_query(a["source"], a["query"], a.get("save_as")),
    "save_profile": lambda ws, a: _save_profile(ws, a["markdown"]),
}


def execute(ws: Workspace, name: str, args: dict) -> tuple[str, bool, float]:
    """Run one tool. Returns (result text, is_error, latency in ms)."""
    started = time.perf_counter()
    try:
        handler = _HANDLERS.get(name)
        if handler is None:
            raise ToolError(f"Unknown tool '{name}'.")
        text, is_error = json.dumps(handler(ws, args), default=str), False
    except ToolError as exc:
        text, is_error = str(exc), True
    except KeyError as exc:
        text, is_error = f"Missing argument {exc} for tool '{name}'.", True
    return text, is_error, (time.perf_counter() - started) * 1000
