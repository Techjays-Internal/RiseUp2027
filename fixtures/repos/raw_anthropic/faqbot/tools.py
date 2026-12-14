"""FAQ lookup tool (reads a local JSON file)."""

import json
from pathlib import Path

FAQ_PATH = Path(__file__).parent / "data" / "faq.json"

FAQ_TOOL = {
    "name": "lookup_faq",
    "description": "Look up the FAQ answer for a topic",
    "input_schema": {
        "type": "object",
        "properties": {"topic": {"type": "string"}},
        "required": ["topic"],
    },
}


def lookup_faq(topic: str) -> str:
    with open(FAQ_PATH, encoding="utf-8") as fh:
        return json.load(fh).get(topic, "No answer found.")
