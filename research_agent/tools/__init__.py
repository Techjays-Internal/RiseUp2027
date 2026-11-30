"""Tool registry: the list we SEND to Claude, and the map we use to RUN a requested tool."""

from . import fetch, report, search
from .context import ToolContext

# Sent to Claude on every API call (Claude only ever sees these definitions, never the code).
TOOL_SCHEMAS = [search.SCHEMA, fetch.SCHEMA, report.SCHEMA]

# Tool name (text Claude sends back) -> real Python function.
TOOL_FUNCTIONS = {
    "web_search": search.web_search,
    "fetch_page": fetch.fetch_page,
    "write_report": report.write_report,
}


def run_tool(name: str, tool_input: dict, ctx: ToolContext) -> dict:
    """Run the tool Claude asked for. Unknown tools / bad arguments become error data, not crashes."""
    func = TOOL_FUNCTIONS.get(name)
    if func is None:
        return {"error": f"Unknown tool '{name}'. Available: {list(TOOL_FUNCTIONS)}"}
    try:
        return func(**tool_input, ctx=ctx)
    except TypeError as e:  # wrong / missing arguments
        return {"error": f"Bad arguments for {name}: {e}"}
    except Exception as e:  # any other failure inside the tool
        return {"error": f"{name} failed: {type(e).__name__}: {e}"}


__all__ = ["TOOL_SCHEMAS", "TOOL_FUNCTIONS", "ToolContext", "run_tool"]
