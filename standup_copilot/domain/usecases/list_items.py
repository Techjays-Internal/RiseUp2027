"""Lists tracker items for display."""
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.repositories.tracker_repository import TrackerReader


class ListItems:
    def __init__(self, reader: TrackerReader) -> None:
        self._reader = reader

    def execute(self, open_only: bool) -> list[TrackerItem]:
        return self._reader.list_open() if open_only else self._reader.all()
