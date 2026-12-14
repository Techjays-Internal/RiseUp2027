"""One shape for every tool error, written for the MODEL to read and act on.

A stack trace means nothing to Claude. What it needs is: what went wrong, whether trying
the same thing again could work, and what to do instead. So every failure is returned as

    {"error": "<what happened>", "error_type": "<category>", "retryable": bool, "hint": "<next move>"}

`error` stays a plain string so existing code (tracer, evals, `"error" in result`) still works.
"""

# error_type values
INVALID_ARGS = "invalid_arguments"
UNKNOWN_TOOL = "unknown_tool"
TIMEOUT = "timeout"
NETWORK = "network"
RATE_LIMITED = "rate_limited"
HTTP = "http_error"
NO_CONTENT = "no_content"
BUDGET = "budget_exhausted"
INTERNAL = "internal_error"


def tool_error(error_type: str, message: str, hint: str, retryable: bool = False, **extra) -> dict:
    return {**extra, "error": message, "error_type": error_type, "retryable": retryable, "hint": hint}
