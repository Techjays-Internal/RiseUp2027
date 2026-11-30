"""The mailbox slice on disk, and the two lookups the agent's tools use.

Both lookups return only mail sent before the run's `as_of`. Every result
is cut to a fixed size, because the model's context is small (8,192 tokens).
"""

import bisect
import collections
import json
import pathlib
import re
from typing import Any

from utility_driven_rag_agent.gathering.domain import mail

SEARCH_MAX = 8
SNIPPET_CHARS = 240
THREAD_MESSAGES = 6
THREAD_CHARS = 700

_WORD = re.compile(r"[a-z0-9]+")
_SPACE = re.compile(r"\s+")


def _flat(text: str) -> str:
    return _SPACE.sub(" ", text).strip()


class JsonlMailbox:
    """One person's mail, read once from a JSONL file.

    Implements `gathering_service.MailStore`.
    """

    def __init__(self, path: pathlib.Path) -> None:
        """Loads the file and counts the words of every message once.

        Args:
            path: A file with one message per line, as `make data` writes it.
        """
        lines = path.read_text("utf-8").splitlines()
        loaded = [_message(json.loads(line)) for line in lines if line.strip()]
        # Oldest first, so "mail before as_of" is always a prefix.
        self._messages = sorted(loaded, key=lambda message: message.sent_at)
        self._sent_at = [message.sent_at for message in self._messages]
        self._by_id = {message.id: message for message in self._messages}
        self._documents: list[collections.Counter[str]] = []
        self._lengths: list[int] = []
        self._threads: dict[str, list[int]] = {}
        for position, message in enumerate(self._messages):
            # Subject, new text and quoted text: 535 messages have no body.
            found = mail.words(
                f"{message.subject} {message.body} {message.quoted}"
            )
            self._documents.append(collections.Counter(found))
            self._lengths.append(len(found))
            self._threads.setdefault(message.thread_id, []).append(position)

    def find(self, message_id: str) -> mail.Message | None:
        """Returns the message with this id, or None."""
        return self._by_id.get(message_id)

    def _visible(self, as_of: str | None) -> int:
        """How many messages, counted from the oldest, were sent before."""
        if as_of is None:
            return len(self._messages)
        return bisect.bisect_left(self._sent_at, as_of)

    def search(
        self, query: str, limit: int, as_of: str | None
    ) -> dict[str, Any]:
        """Keyword search (BM25) over mail sent before `as_of`.

        Args:
            query: Keywords.
            limit: How many results, cut to 1..8.
            as_of: Only mail sent before this time. None: all of it.

        Returns:
            `matches_in_mailbox` and `results`, each with id, thread_id,
            date, from, subject and a snippet.
        """
        limit = max(1, min(limit, SEARCH_MAX))
        visible = self._visible(as_of)
        found = mail.scores(
            self._documents[:visible],
            self._lengths[:visible],
            frozenset(mail.words(query)),
        )
        ranked = sorted(
            (
                (score, self._messages[position])
                for position, score in enumerate(found)
                if score > 0
            ),
            key=lambda pair: (-pair[0], pair[1].id),
        )
        longest_first = sorted(
            set(_WORD.findall(query.lower())), key=len, reverse=True
        )
        results = [
            {
                "id": message.id,
                "thread_id": message.thread_id,
                "date": message.sent_at[:10],
                "from": message.sender,
                "subject": message.subject[:80],
                "snippet": _snippet(message, longest_first),
            }
            for _, message in ranked[:limit]
        ]
        return {"matches_in_mailbox": len(ranked), "results": results}

    def thread(self, thread_id: str, as_of: str | None) -> dict[str, Any]:
        """The newest messages of one thread sent before `as_of`.

        A thread is every message with the same cleaned subject, so it can
        be long. Only the last six are returned, oldest first.

        Returns:
            `thread_id`, `older_messages_left_out` and `messages`. For an
            unknown id: `error` and `hint`, for the model to act on.
        """
        if thread_id not in self._threads:
            return {
                "error": f"no thread with id {thread_id!r}",
                "hint": (
                    "Use a thread_id exactly as search_mail returned it. "
                    "Message ids start with m-, thread ids with t-."
                ),
            }
        visible = self._visible(as_of)
        earlier = [
            self._messages[position]
            for position in self._threads[thread_id]
            if position < visible
        ]
        shown = earlier[-THREAD_MESSAGES:]
        messages: list[dict[str, Any]] = []
        for message in shown:
            text = _flat(message.body)
            if len(text) < THREAD_CHARS and message.quoted:
                text = f"{text} [quoted] {_flat(message.quoted)}".strip()
            messages.append(
                {
                    "id": message.id,
                    "date": message.sent_at[:10],
                    "from": message.sender,
                    "to": list(message.to[:3]),
                    "subject": message.subject[:80],
                    "text": text[:THREAD_CHARS],
                }
            )
        return {
            "thread_id": thread_id,
            "older_messages_left_out": len(earlier) - len(shown),
            "messages": messages,
        }


def _message(raw: dict[str, Any]) -> mail.Message:
    return mail.Message(
        id=raw["id"],
        thread_id=raw["thread_id"],
        sent_at=raw["sent_at"],
        sender=raw["from"],
        to=tuple(raw["to"]),
        cc=tuple(raw["cc"]),
        subject=raw["subject"],
        body=raw["body"],
        quoted=raw["quoted"],
    )


def _snippet(message: mail.Message, longest_first: list[str]) -> str:
    """A window of text around the longest query word that occurs."""
    text = _flat(f"{message.body} {message.quoted}")
    lowered = text.lower()
    start = 0
    for word in longest_first:
        found = lowered.find(word)
        if found >= 0:
            start = max(0, found - SNIPPET_CHARS // 3)
            break
    return text[start : start + SNIPPET_CHARS]
