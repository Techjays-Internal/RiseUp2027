"""The mailbox slice on disk, and the two lookups the agent's tools use.

Both lookups return only mail sent before the run's `as_of`. Every result
is cut to a fixed size, because the model's context is small (8,192 tokens).
"""

import bisect
import collections
import json
import pathlib
import re
import time
from typing import Any

from utility_driven_rag_agent.gathering.domain import candidates
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import needs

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
        self._position = {
            message.id: position
            for position, message in enumerate(self._messages)
        }
        # For the utility agent only, so built on first use.
        self._by_figure: dict[str, list[int]] | None = None
        self._rarities: dict[tuple[int, str], float] = {}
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

    def text_scores(self, query: str, as_of: str | None) -> dict[str, float]:
        """The BM25 score of every message sent before `as_of`, by id.

        Zero means the message shares no word with the query.
        """
        visible = self._visible(as_of)
        found = mail.scores(
            self._documents[:visible],
            self._lengths[:visible],
            frozenset(mail.words(query)),
        )
        return {
            self._messages[position].id: score
            for position, score in enumerate(found)
        }

    def ids_before(self, as_of: str | None) -> list[str]:
        """The ids of all mail sent before `as_of`, oldest first."""
        return [m.id for m in self._messages[: self._visible(as_of)]]

    def all_messages(self) -> list[mail.Message]:
        """Every message, oldest first."""
        return list(self._messages)

    def _rarity(self, word: str, visible: int) -> float:
        key = (visible, word)
        if key not in self._rarities:
            containing = sum(
                1 for document in self._documents[:visible] if word in document
            )
            self._rarities[key] = mail.rarity(visible, containing)
        return self._rarities[key]

    def _share(
        self, position: int, query: frozenset[str], visible: int
    ) -> float:
        rarities = {word: self._rarity(word, visible) for word in query}
        return mail.share(self._documents[position], query, rarities)

    def _by_text(self, query: str, limit: int, visible: int) -> list[int]:
        found = mail.scores(
            self._documents[:visible],
            self._lengths[:visible],
            frozenset(mail.words(query)),
        )
        ranked = sorted(
            (
                (score, self._messages[position].id, position)
                for position, score in enumerate(found)
                if score > 0
            ),
            key=lambda found: (-found[0], found[1]),
        )
        return [position for _, _, position in ranked[:limit]]

    def _by_figures(
        self,
        figures: list[str],
        source_id: str,
        limit: int,
        visible: int,
        max_messages: int,
    ) -> list[int]:
        """The newest messages sharing a figure that few messages share."""
        if self._by_figure is None:
            index: dict[str, list[int]] = {}
            for position, message in enumerate(self._messages):
                for figure in candidates.figures_of(message):
                    index.setdefault(figure, []).append(position)
            self._by_figure = index
        source = self._position.get(source_id)
        found: set[int] = set()
        for figure in figures:
            sharing = [
                position
                for position in self._by_figure.get(figure, [])
                if position < visible and position != source
            ]
            # A figure in many mails (a phone number, a zip code) links
            # nothing. The other figures still count.
            if 0 < len(sharing) <= max_messages:
                found.update(sharing)
        return sorted(found)[-limit:]

    def find_candidates(
        self,
        request: candidates.LookupRequest,
        context: candidates.LookupContext,
    ) -> candidates.Found:
        """Runs one lookup of the utility agent over mail before `as_of`.

        Text routes rank by BM25, as `search` does. The thread route gives
        the newest messages of a thread. The figures route gives the
        newest messages that share a figure. Every hit comes with the
        facts scoring reads, taken from the message's full text.
        """
        started = time.perf_counter()
        visible = self._visible(context.as_of)
        if request.route is candidates.Route.THREAD:
            positions = [
                position
                for position in self._threads.get(request.thread_id, [])
                if position < visible
            ][-request.limit :]
        elif request.route is candidates.Route.FIGURES:
            positions = self._by_figures(
                request.figures,
                request.source_id,
                request.limit,
                visible,
                context.figure_max_messages,
            )
        else:
            positions = self._by_text(request.query, request.limit, visible)

        # A need with no query of its own is matched by the trigger's
        # words or the goal's, whichever fits the message better.
        general = [
            frozenset(mail.words(text))
            for text in (context.trigger_text, context.goal or "")
        ]
        queries = {
            kind: [
                frozenset(mail.words(query))
                for query in context.need_queries.get(kind, [])
            ]
            or [query for query in general if query]
            for kind in needs.NeedKind
        }
        hits = [
            candidates.describe(
                self._messages[position],
                owner=context.owner,
                people=context.people,
                share={
                    kind: max(
                        (
                            self._share(position, query, visible)
                            for query in queries[kind]
                        ),
                        default=0.0,
                    )
                    for kind in needs.NeedKind
                },
            )
            for position in positions
            if self._messages[position].id != context.trigger_id
        ]
        return candidates.Found(
            request=request,
            hits=hits,
            latency_seconds=round(time.perf_counter() - started, 3),
        )

    def duplicates(
        self, taken_ids: list[str], candidate_ids: list[str]
    ) -> list[str]:
        """The candidates whose new text a taken item already holds."""
        taken = [self._by_id[i] for i in taken_ids if i in self._by_id]
        return [
            message_id
            for message_id in candidate_ids
            if message_id in self._by_id
            and candidates.is_duplicate(self._by_id[message_id], taken)
        ]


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
