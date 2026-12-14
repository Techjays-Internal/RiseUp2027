"""In-memory SettingsStore (tests)."""
from collections.abc import Mapping

from standup_copilot.domain.repositories.settings_store import SettingsStore


class InMemorySettingsStore(SettingsStore):
    def __init__(self, values: Mapping[str, str] | None = None) -> None:
        self._values = dict(values or {})

    def get(self, name: str) -> str:
        return self._values.get(name, "")

    def save(self, values: Mapping[str, str]) -> None:
        for name, value in values.items():
            value = value.strip()
            if value:
                self._values[name] = value
            else:
                self._values.pop(name, None)
