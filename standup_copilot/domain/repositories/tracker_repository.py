"""Tracker persistence abstractions (interface-segregated reader/writer)."""
from abc import ABC, abstractmethod

from standup_copilot.domain.entities.extraction import ItemType
from standup_copilot.domain.entities.tracker_item import TrackerItem


class TrackerReader(ABC):
    @abstractmethod
    def get(self, id: int) -> TrackerItem | None: ...

    @abstractmethod
    def search(
        self, query: str, type: ItemType | None = None, limit: int = 10
    ) -> list[TrackerItem]:
        """Literal, Unicode-case-insensitive substring match on summary or owner.

        Results are ordered by id ascending.
        """

    @abstractmethod
    def list_open(self, type: ItemType | None = None) -> list[TrackerItem]:
        """Open items, ordered by id ascending."""

    @abstractmethod
    def all(self) -> list[TrackerItem]:
        """Every item, ordered by id ascending."""


class TrackerWriter(ABC):
    @abstractmethod
    def add(self, item: TrackerItem) -> int:
        """Persist a new item and return its id.

        Raises ValueError if the item carries an explicit id that already exists.
        """

    @abstractmethod
    def save(self, item: TrackerItem) -> None:
        """Update an existing item; raise KeyError if its id is unknown."""

    @abstractmethod
    def seed(self, items: list[TrackerItem]) -> None:
        """Bulk-load items, keeping their given ids.

        Raises ValueError if any item has no id; nothing is inserted in that case.
        """


class TrackerRepository(TrackerReader, TrackerWriter):
    """A full tracker store: both read and write sides."""
