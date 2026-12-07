"""Dict-backed TrackerRepository; returns copies so callers can't mutate state."""
from standup_copilot.domain.entities.extraction import ItemType
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.repositories.tracker_repository import TrackerRepository


class InMemoryTrackerRepository(TrackerRepository):
    def __init__(self) -> None:
        self._items: dict[int, TrackerItem] = {}
        self._next_id = 1

    def _sorted(self) -> list[TrackerItem]:
        return [self._items[k] for k in sorted(self._items)]

    def get(self, id: int) -> TrackerItem | None:
        item = self._items.get(id)
        return item.model_copy() if item else None

    def search(
        self, query: str, type: ItemType | None = None, limit: int = 10
    ) -> list[TrackerItem]:
        q = query.lower()
        hits = [
            i.model_copy()
            for i in self._sorted()
            if (type is None or i.type == type)
            and (q in i.summary.lower() or q in i.owner.lower())
        ]
        return hits[:limit]

    def list_open(self, type: ItemType | None = None) -> list[TrackerItem]:
        return [
            i.model_copy()
            for i in self._sorted()
            if i.state == "open" and (type is None or i.type == type)
        ]

    def add(self, item: TrackerItem) -> int:
        if item.id is not None and item.id in self._items:
            raise ValueError(f"item id {item.id} already exists")
        new_id = item.id if item.id is not None else self._next_id
        self._items[new_id] = item.model_copy(update={"id": new_id})
        self._next_id = max(self._next_id, new_id + 1)
        return new_id

    def save(self, item: TrackerItem) -> None:
        if item.id is None or item.id not in self._items:
            raise KeyError(item.id)
        self._items[item.id] = item.model_copy()

    def seed(self, items: list[TrackerItem]) -> None:
        if any(item.id is None for item in items):
            raise ValueError("seed items must have ids")
        for item in items:
            assert item.id is not None
            self._items[item.id] = item.model_copy()
            self._next_id = max(self._next_id, item.id + 1)

    def all(self) -> list[TrackerItem]:
        return [i.model_copy() for i in self._sorted()]
