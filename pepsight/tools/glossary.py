from pathlib import Path
from typing import Any

from pepsight.tools.results import ToolResult

GLOSSARY_PATH = Path(__file__).resolve().parents[1] / "knowledge" / "glossary.md"

GLOSSARY_TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "get_business_glossary",
        "description": (
            "Return Pepcare's business definitions: what plans, statuses and type codes "
            "mean, and the official way to count practices on a plan, referrals, "
            "evaluations and other metrics. Call it before writing a query that "
            "involves plans, subscriptions, statuses, type codes or business counts. "
            "Its definitions override your own interpretation."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
}


def get_business_glossary(path: Path = GLOSSARY_PATH) -> ToolResult:
    try:
        return ToolResult(path.read_text())
    except OSError as exc:
        return ToolResult(f"Glossary unavailable: {exc}", is_error=True)
