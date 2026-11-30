"""The mailbox and the two tools the raw loop offers the model.

Both tools return only mail sent before the run's `as_of`. Every tool
result is cut to a fixed size, because the model's context is small.
"""

import json
import pathlib
import re
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[2]
MAILBOX = ROOT / "data" / "mailbox"

# search_mail reuses the BM25 that proved case A in Step 1.
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import keyword_rank  # noqa: E402

SEARCH_DEFAULT = 5
SEARCH_MAX = 8
SNIPPET_CHARS = 240
THREAD_MESSAGES = 6
THREAD_CHARS = 700

_WORD = re.compile(r"[a-z0-9]+")
_SPACE = re.compile(r"\s+")

# Tool schemas, written by hand in the shape /v1/chat/completions expects.
SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_mail",
            "description": (
                "Keyword search over the mailbox owner's earlier mail. "
                "Returns the best matches: id, thread_id, date, sender, "
                "subject and a short snippet."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Keywords, such as names, companies, "
                            "contract numbers or amounts."
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "How many results, 1 to 8. Default 5.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_thread",
            "description": (
                "Read the messages of one thread, oldest first. "
                "Use a thread_id that search_mail returned."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "thread_id": {
                        "type": "string",
                        "description": "Looks like t-815342f855.",
                    },
                },
                "required": ["thread_id"],
            },
        },
    },
]

# name -> {argument: (type, required)}. The hand-rolled input validation.
_ARGUMENTS: dict[str, dict[str, tuple[type, bool]]] = {
    "search_mail": {"query": (str, True), "limit": (int, False)},
    "get_thread": {"thread_id": (str, True)},
}


def _flat(text: str) -> str:
    return _SPACE.sub(" ", text).strip()


def _error(message: str, hint: str) -> dict[str, Any]:
    return {"error": message, "hint": hint}


class Mailbox:
    """The slice, seen as it was just before `as_of`."""

    def __init__(self, as_of: str | None) -> None:
        """Loads the slice.

        Args:
            as_of: Tools return only mail sent before this time. None means
                the whole mailbox.
        """
        lines = (MAILBOX / "messages.jsonl").read_text("utf-8").splitlines()
        self.messages: list[dict[str, Any]] = [json.loads(x) for x in lines]
        self.by_id = {m["id"]: m for m in self.messages}
        self.thread_ids = {m["thread_id"] for m in self.messages}
        # "9999" sorts after every real sent_at.
        self.as_of = as_of or "9999"
        # Every message id a tool handed to the model in this run.
        self.returned: set[str] = set()

    def search_mail(
        self, query: str, limit: int = SEARCH_DEFAULT
    ) -> dict[str, Any]:
        """BM25 over subject, body and quoted text of earlier mail."""
        limit = max(1, min(limit, SEARCH_MAX))
        stand_in = {"subject": "", "body": query, "sent_at": self.as_of}
        ranked = keyword_rank.rank(self.messages, stand_in)
        words = sorted(set(_WORD.findall(query.lower())), key=len, reverse=True)
        results: list[dict[str, Any]] = []
        for _, message in ranked[:limit]:
            self.returned.add(message["id"])
            results.append(
                {
                    "id": message["id"],
                    "thread_id": message["thread_id"],
                    "date": message["sent_at"][:10],
                    "from": message["from"],
                    "subject": message["subject"][:80],
                    "snippet": _snippet(message, words),
                }
            )
        return {"matches_in_mailbox": len(ranked), "results": results}

    def get_thread(self, thread_id: str) -> dict[str, Any]:
        """The thread's earlier messages, oldest first, cut to fit."""
        if thread_id not in self.thread_ids:
            return _error(
                f"no thread with id {thread_id!r}",
                "Use a thread_id exactly as search_mail returned it. "
                "Message ids start with m-, thread ids with t-.",
            )
        earlier = [
            m
            for m in self.messages
            if m["thread_id"] == thread_id and m["sent_at"] < self.as_of
        ]
        shown = earlier[-THREAD_MESSAGES:]
        messages: list[dict[str, Any]] = []
        for message in shown:
            self.returned.add(message["id"])
            text = _flat(message["body"])
            if len(text) < THREAD_CHARS and message["quoted"]:
                text = f"{text} [quoted] {_flat(message['quoted'])}".strip()
            messages.append(
                {
                    "id": message["id"],
                    "date": message["sent_at"][:10],
                    "from": message["from"],
                    "to": message["to"][:3],
                    "subject": message["subject"][:80],
                    "text": text[:THREAD_CHARS],
                }
            )
        return {
            "thread_id": thread_id,
            "older_messages_left_out": len(earlier) - len(shown),
            "messages": messages,
        }

    def call(self, name: Any, raw_arguments: Any) -> dict[str, Any]:
        """Checks one tool call and runs it.

        A bad call never raises. It returns `{"error", "hint"}`, which goes
        back to the model so it can correct itself.
        """
        if name not in _ARGUMENTS:
            return _error(
                f"unknown tool {name!r}",
                f"The tools are: {', '.join(_ARGUMENTS)}.",
            )
        arguments = raw_arguments
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments or "{}")
            except json.JSONDecodeError as problem:
                return _error(
                    f"arguments are not valid JSON: {problem.msg}",
                    "Send the arguments as one JSON object.",
                )
        if not isinstance(arguments, dict):
            return _error(
                "arguments must be a JSON object",
                f"Expected fields: {', '.join(_ARGUMENTS[name])}.",
            )
        expected = _ARGUMENTS[name]
        for field in arguments:
            if field not in expected:
                return _error(
                    f"unexpected argument {field!r} for {name}",
                    f"Allowed fields: {', '.join(expected)}.",
                )
        for field, (kind, required) in expected.items():
            if field not in arguments:
                if required:
                    return _error(
                        f"missing argument {field!r} for {name}",
                        f"{field} must be a {kind.__name__}.",
                    )
                continue
            value = arguments[field]
            if kind is int and isinstance(value, float) and value.is_integer():
                value = arguments[field] = int(value)
            if not isinstance(value, kind) or isinstance(value, bool):
                return _error(
                    f"argument {field!r} must be a {kind.__name__}",
                    f"Got {type(value).__name__}: {value!r}.",
                )
            if isinstance(value, str) and not value.strip():
                return _error(
                    f"argument {field!r} is empty",
                    "Give it a value.",
                )
        return getattr(self, name)(**arguments)


def _snippet(message: dict[str, Any], words: list[str]) -> str:
    """A window of text around the longest query word that occurs."""
    text = _flat(f"{message['body']} {message['quoted']}")
    lowered = text.lower()
    start = 0
    for word in words:
        found = lowered.find(word)
        if found >= 0:
            start = max(0, found - SNIPPET_CHARS // 3)
            break
    return text[start : start + SNIPPET_CHARS]


def count_items(result: dict[str, Any]) -> int:
    """How many messages a tool result holds."""
    return len(result.get("results", result.get("messages", [])))
