"""OpenAI-compatible tool definitions for the LangGraph research agent (Thursday).

Tuesday's definitions.py is left unchanged for the raw loop. No `strict` flag:
subAPI rejects strict function calling. The ToolRegistry validates arguments.
"""

from tools.analytics import PERIOD_DAYS
from tools.definitions import SEARCH_MUTUAL_FUNDS
from tools.stock_tools import STOCK_PERIODS

FUND_PERIODS = list(PERIOD_DAYS)

# Validation limits (enforced by the ToolRegistry, Week 2 Day 2)
SCHEME_CODE = {"type": "integer", "minimum": 1, "maximum": 99999999}
ISO_DATE = {"type": "string", "pattern": r"\d{4}-\d{2}-\d{2}"}

GET_MUTUAL_FUND_NAV = {
    "type": "function",
    "function": {
        "name": "get_mutual_fund_nav",
        "description": (
            "Get the latest NAV and NAV date of a mutual fund scheme from MFapi.in, and optionally its "
            "performance over a period. Requires a numeric scheme code from search_mutual_funds. "
            "For a period, pass either 'period' (relative to the latest NAV date) or 'start_date' "
            "(and optionally 'end_date'). Returns start/end NAV, the actual dates used, and return_pct / "
            "cagr_pct computed in Python. Quote these numbers; do not calculate your own."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "scheme_code": {**SCHEME_CODE, "description": "Numeric MFapi.in scheme code (1-8 digits), e.g. 102000."},
                "period": {"type": "string", "enum": FUND_PERIODS,
                           "description": "Relative period ending at the latest NAV date, e.g. '1y' for the last year."},
                "start_date": {**ISO_DATE, "description": "Start date, YYYY-MM-DD."},
                "end_date": {**ISO_DATE, "description": "End date, YYYY-MM-DD (defaults to the latest NAV date)."},
            },
            "required": ["scheme_code"],
            "additionalProperties": False,
        },
    },
}

COMPARE_MUTUAL_FUNDS = {
    "type": "function",
    "function": {
        "name": "compare_mutual_funds",
        "description": (
            "Compare the historical performance of 2 to 4 mutual fund schemes over the same period. "
            "Fetches each fund's NAV history, aligns all funds to the common date range they all have "
            "data for, and computes each return in Python. If histories differ, 'ranges_differ' is true "
            "and 'note' explains the range actually used. Use scheme codes from search_mutual_funds."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "scheme_codes": {"type": "array", "items": SCHEME_CODE, "minItems": 2, "maxItems": 4,
                                 "description": "2 to 4 numeric scheme codes."},
                "period": {"type": "string", "enum": FUND_PERIODS, "description": "Relative period, e.g. '1y'."},
                "start_date": {**ISO_DATE, "description": "Start date, YYYY-MM-DD."},
                "end_date": {**ISO_DATE, "description": "End date, YYYY-MM-DD."},
            },
            "required": ["scheme_codes"],
            "additionalProperties": False,
        },
    },
}

GET_STOCK_HISTORY = {
    "type": "function",
    "function": {
        "name": "get_stock_history",
        "description": (
            "Get recent daily closing prices for an Indian stock listed on BSE from Alpha Vantage. "
            "Symbol format: TICKER.BSE (e.g. RELIANCE.BSE, TCS.BSE). Only the last ~100 trading days are "
            "available; use 'max' for all of them. Returns start/end close, high/low and return_pct "
            "computed in Python. Prices are end-of-day, not real-time."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "maxLength": 30, "description": "BSE symbol, e.g. RELIANCE.BSE."},
                "period": {"type": "string", "enum": STOCK_PERIODS, "description": "1w, 1m, 3m or max."},
            },
            "required": ["symbol", "period"],
            "additionalProperties": False,
        },
    },
}

RESEARCH_TOOL_DEFINITIONS = [SEARCH_MUTUAL_FUNDS, GET_MUTUAL_FUND_NAV, COMPARE_MUTUAL_FUNDS, GET_STOCK_HISTORY]
