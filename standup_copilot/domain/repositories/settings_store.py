"""Port: the owner's saved app settings (model gateway, engine, title filter)."""
from abc import ABC, abstractmethod
from collections.abc import Mapping


class SettingsStore(ABC):
    @abstractmethod
    def get(self, name: str) -> str:
        """The saved value, or "" when unset."""

    @abstractmethod
    def save(self, values: Mapping[str, str]) -> None:
        """Set each name; an empty (or whitespace-only) value removes it.
        Names not in ``values`` are left untouched."""
