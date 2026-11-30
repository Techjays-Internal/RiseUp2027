"""OpenAI-compatible tool definitions (JSON schemas) sent to the LLM.

These describe *what* each tool does and which arguments it accepts. The Python
implementations live in mutual_fund_tools.py and are linked to these
definitions by the ToolRegistry.

Note: subAPI emulates function calling and does NOT validate arguments against
these schemas, so the registry validates them before execution. `strict` is not
used because subAPI rejects `strict: true`.
"""

SEARCH_MUTUAL_FUNDS = {
    "type": "function",
    "function": {
        "name": "search_mutual_funds",
        "description": (
            "Search Indian mutual fund schemes by name using MFapi.in. "
            "Returns matching scheme names and their numeric scheme codes. "
            "Use this whenever you need a scheme code you do not already have "
            "from an earlier tool result. Fund names change over time; if a "
            "search returns no matches you may try one shorter or current name."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Fund name or keyword, e.g. 'HDFC Large Cap'.",
                }
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
}

GET_MUTUAL_FUND_NAV = {
    "type": "function",
    "function": {
        "name": "get_mutual_fund_nav",
        "description": (
            "Get the latest available NAV (net asset value) and NAV date for a "
            "mutual fund scheme from MFapi.in. Requires a numeric scheme code "
            "obtained from search_mutual_funds. Never guess a scheme code."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "scheme_code": {
                    "type": "integer",
                    "description": "Numeric MFapi.in scheme code, e.g. 102000.",
                }
            },
            "required": ["scheme_code"],
            "additionalProperties": False,
        },
    },
}
