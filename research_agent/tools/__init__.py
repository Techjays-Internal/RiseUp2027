"""Tool registry: the list we SEND to Claude, and the map we use to RUN a requested tool."""

from . import fetch, report, search
from .context import ToolContext
from .errors import INTERNAL, INVALID_ARGS, UNKNOWN_TOOL, tool_error
from .validation import validate_args

# Sent to Claude on every API call (Claude only ever sees these definitions, never the code).
TOOL_SCHEMAS = [search.SCHEMA, fetch.SCHEMA, report.SCHEMA]

# Tool name (text Claude sends back) -> real Python function.
TOOL_FUNCTIONS = {
    "web_search": search.web_search,
    "fetch_page": fetch.fetch_page,
    "write_report": report.write_report,
}


def run_tool(name: str, tool_input: dict, ctx: ToolContext) -> dict:
    """Run the tool Claude asked for. Nothing in here may crash the agent:
    unknown tools, bad arguments and failures inside a tool all become error DATA
    (see errors.py) that Claude can read and act on."""
    func = TOOL_FUNCTIONS.get(name)
    if func is None:
        return tool_error(UNKNOWN_TOOL, f"Unknown tool '{name}'.",
                          f"Use one of: {', '.join(TOOL_FUNCTIONS)}.")

    # Guard: validate arguments against the tool's schema BEFORE running it.
    try:
        args = validate_args(name, tool_input)
    except ValueError as e:
        return tool_error(INVALID_ARGS, f"Invalid arguments for {name}: {e}",
                          "Fix the arguments listed above and call the tool again.")

    try:
        return func(**args, ctx=ctx)
    except Exception as e:  # a bug or an unexpected failure inside the tool: no stack trace
        return tool_error(INTERNAL, f"{name} failed unexpectedly ({type(e).__name__}: {str(e)[:200]}).",
                          "This is not caused by your arguments. Try a different query/URL, "
                          "or continue with the sources you already have.")


__all__ = ["TOOL_SCHEMAS", "TOOL_FUNCTIONS", "ToolContext", "run_tool"]
