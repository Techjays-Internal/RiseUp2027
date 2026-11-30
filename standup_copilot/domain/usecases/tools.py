"""Read-only agent tools. Each tool is its own class (open/closed)."""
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
        "Search existing tracker items by text in summary or owner, "
        "optionally filtered by item type."
    )
    args_model = SearchTrackerArgs

    def __init__(self, reader: TrackerReader) -> None:
        self._reader = reader

    def run(self, args: BaseModel) -> dict:
        assert isinstance(args, SearchTrackerArgs)
        items = self._reader.search(args.query, type=args.type)
        return {"items": [i.model_dump(mode="json") for i in items]}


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
