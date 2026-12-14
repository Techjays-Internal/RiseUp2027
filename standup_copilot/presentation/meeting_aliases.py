"""Meeting title aliases: a user-editable JSON map of calendar title -> tracker slug."""
import json
from pathlib import Path

from standup_copilot.domain.rules.meetings import is_valid_slug

DEFAULT_ALIASES = {"Acme Update Standup": "acme-standup"}


def load_or_create_aliases(path: Path) -> dict[str, str]:
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_ALIASES, indent=2) + "\n", encoding="utf-8")
        return dict(DEFAULT_ALIASES)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError(f"{path}: invalid JSON ({e})") from e
    if not isinstance(raw, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in raw.items()
    ):
        raise ValueError(f"{path}: aliases must be a JSON object of title -> slug strings")
    for key, slug in raw.items():
        if not is_valid_slug(slug):
            raise ValueError(
                f"{path}: invalid slug '{slug}' for alias '{key}' "
                "(use lowercase letters, digits, '-')")
    return raw
