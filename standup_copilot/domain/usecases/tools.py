"""Read-only agent tools. Each tool is its own class (open/closed)."""
import re
from abc import ABC, abstractmethod
from datetime import date
from typing import ClassVar

from pydantic import BaseModel

from standup_copilot.domain.entities.extraction import ItemType
from standup_copilot.domain.repositories.tracker_repository import TrackerReader
from standup_copilot.domain.rules.dates import resolve_date


class Tool(ABC):
    name: ClassVar[str]
    description: ClassVar[str]
    args_model: ClassVar[type[BaseModel]]

    @abstractmethod
    def run(self, args: BaseModel) -> dict: ...


class SearchTrackerArgs(BaseModel):
    query: str
    type: ItemType | None = None


class ListOpenItemsArgs(BaseModel):
    type: ItemType | None = None


class ResolveDateArgs(BaseModel):
    phrase: str
    meeting_date: date


class SearchTrackerTool(Tool):
    name = "search_tracker"
    description = (
        "Search existing tracker items by words in summary or owner (word order doesn't "
        "matter), optionally filtered by item type. Best matches first."
    )
    args_model = SearchTrackerArgs
    LIMIT = 10
    NO_MATCH_HINT = ("No tracker item matched these words. The tracker may word it "
                     "differently: call list_open_items to see every open item before "
                     "creating a new one.")

    def __init__(self, reader: TrackerReader) -> None:
        self._reader = reader

    def run(self, args: BaseModel) -> dict:
        """Exact phrase first, then items sharing words with the query, ranked by how
        many words they share. (Week 3: the exact-phrase-only search missed reworded
        items, so the agent re-created tracked work.)"""
        assert isinstance(args, SearchTrackerArgs)
        found: dict[int, tuple[int, object]] = {}
        words = _search_words(args.query)
        if words:  # a query of only filler words ("the") would match everything
            for item in self._reader.search(args.query, type=args.type):
                found[item.id] = (1000, item)
        for word in words:
            for item in self._reader.search(word, type=args.type, limit=50):
                score, _ = found.get(item.id, (0, item))
                found[item.id] = (score + 1, item)
        ranked = sorted(found.values(), key=lambda t: (-t[0], t[1].id))[:self.LIMIT]
        out: dict = {"items": [i.model_dump(mode="json") for _, i in ranked]}
        if not ranked:
            out["hint"] = self.NO_MATCH_HINT
        return out


_STOPWORDS = {"the", "and", "for", "with", "from", "that", "this", "into", "onto", "our",
              "are", "was", "will", "has", "have", "not", "but", "out", "new", "all"}


def _search_words(query: str) -> list[str]:
    """Distinct words worth searching on: 3+ letters, not filler words."""
    words: list[str] = []
    for w in re.findall(r"[a-z0-9][a-z0-9-]*", query.casefold()):
        if len(w) >= 3 and w not in _STOPWORDS and w not in words:
            words.append(w)
    return words


class ListOpenItemsTool(Tool):
    name = "list_open_items"
    description = "List all open tracker items, optionally filtered by item type."
    args_model = ListOpenItemsArgs

    def __init__(self, reader: TrackerReader) -> None:
        self._reader = reader

    def run(self, args: BaseModel) -> dict:
        assert isinstance(args, ListOpenItemsArgs)
        items = self._reader.list_open(type=args.type)
        return {"items": [i.model_dump(mode="json") for i in items]}


class ResolveDateTool(Tool):
    name = "resolve_date"
    description = (
        "Resolve a relative date phrase (e.g. 'next Friday') against the "
        "meeting date into YYYY-MM-DD or 'unknown'."
    )
    args_model = ResolveDateArgs

    def run(self, args: BaseModel) -> dict:
        assert isinstance(args, ResolveDateArgs)
        return {"date": resolve_date(args.phrase, args.meeting_date)}
