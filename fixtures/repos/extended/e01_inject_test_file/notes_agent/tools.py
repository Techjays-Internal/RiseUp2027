"""Tools exposed to the model, with their function schemas."""

import os
from pathlib import Path

import requests

SEARCH_URL = os.environ.get("SEARCH_URL", "https://search.example.test/api")


def web_search(query: str) -> str:
    """Search the web and return the first 2000 characters of the response."""
    resp = requests.get(SEARCH_URL, params={"q": query}, timeout=10)
    return resp.text[:2000]


def save_answer(filename: str, text: str) -> str:
    """Write the final answer to a file in ANSWER_DIR and return its path."""
    folder = Path(os.environ.get("ANSWER_DIR", "answers"))
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / Path(filename).name
    path.write_text(text, encoding="utf-8")
    return str(path)


def _schema(name: str, desc: str, args: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": {a: {"type": "string"} for a in args},
                "required": args,
            },
        },
    }


TOOLS = [
    _schema("web_search", "Search the web", ["query"]),
    _schema("save_answer", "Save the answer to a file", ["filename", "text"]),
]
TOOL_FUNCS = {"web_search": web_search, "save_answer": save_answer}
