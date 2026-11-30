"""SettingsStore backed by a ``.env`` file (the config the CLI and the gateway
clients already read). Other lines and comments are kept; the file is 0600
because it holds the gateway API key."""
import re
from collections.abc import Mapping
from pathlib import Path

from dotenv import dotenv_values

from standup_copilot.data.google.credentials import write_private_file
from standup_copilot.domain.repositories.settings_store import SettingsStore

_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _line_name(line: str) -> str | None:
    body = line.strip()
    if body.startswith("export "):
        body = body[len("export "):].lstrip()
    name, sep, _ = body.partition("=")
    name = name.strip()
    return name if sep and _NAME.match(name) else None


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


class DotenvSettingsStore(SettingsStore):
    def __init__(self, path: Path) -> None:
        self._path = Path(path).expanduser()

    def get(self, name: str) -> str:
        if not self._path.exists():
            return ""
        return (dotenv_values(self._path).get(name) or "").strip()

    def save(self, values: Mapping[str, str]) -> None:
        cleaned = {}
        for name, value in values.items():
            if not _NAME.match(name):
                raise ValueError(f"invalid setting name {name!r}")
            value = value.strip()
            if "\n" in value or "\r" in value:
                raise ValueError(f"{name} must be a single line")
            cleaned[name] = value
        lines = self._path.read_text().splitlines() if self._path.exists() else []
        out, written = [], set()
        for line in lines:
            name = _line_name(line)
            if name not in cleaned:
                out.append(line)
            elif name not in written and cleaned[name]:
                out.append(f"{name}={_quote(cleaned[name])}")
                written.add(name)
            else:
                written.add(name)  # removed, or a duplicate line of a saved name
        out += [f"{n}={_quote(v)}" for n, v in cleaned.items() if v and n not in written]
        write_private_file(self._path, "\n".join(out) + "\n" if out else "")
