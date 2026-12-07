"""Policy values: the numbers behind the rules, read once from policy_values.toml (next to this file).

The rules stay code (skills/<skill>/policy.py, tools/guards.py); only their values live in data, so a
value can change without touching a rule and every action can record which version decided it. A file
that is missing a value stops the import: a guessed default is worse than not starting.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

DATA_FILE = Path(__file__).with_name("policy_values.toml")

# Every value the rules read: section -> key -> type. `load` rejects a file without all of them.
REQUIRED: dict[str, dict[str, type]] = {
    "platform": {"approval_limit_inr": int},
    "returns": {"unopened_window_days": int, "opened_electronics_refund_days": int,
                "clothing_exchange_days": int, "clothing_refund_days": int, "defect_cover_days": int},
    "delivery": {"late_grace_days": int, "not_received_window_days": int},
    "cancel_modify": {"changeable_statuses": list, "pin_code_digits": int},
    "billing": {"bank_reversal_days": int, "refund_arrival_days": int},
    "claims": {"max_recent_claims": int},
}


class PolicyValuesError(RuntimeError):
    """The policy values file is missing, unreadable or incomplete."""


def _check(path: Path, name: str, value: Any, kind: type) -> None:
    ok = isinstance(value, kind) and not isinstance(value, bool)
    if ok and kind is int:
        ok = value >= 0
    if ok and kind is list:
        ok = bool(value) and all(isinstance(v, str) for v in value)
    if not ok:
        want = "a non-empty list of strings" if kind is list else "a whole number, 0 or more"
        raise PolicyValuesError(f"Policy values file {path}: '{name}' must be {want}, got {value!r}.")


def load(path: Path = DATA_FILE) -> dict[str, Any]:
    """Read and check a policy values file. Raises PolicyValuesError naming the file and the key."""
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise PolicyValuesError(f"Policy values file {path} can't be read: {e}") from e
    except tomllib.TOMLDecodeError as e:
        raise PolicyValuesError(f"Policy values file {path} is not valid TOML: {e}") from e
    version = data.get("version")
    if not isinstance(version, str) or not version.strip():
        raise PolicyValuesError(f"Policy values file {path} is missing 'version' (a non-empty string).")
    values: dict[str, Any] = {"version": version.strip()}
    for section, keys in REQUIRED.items():
        table = data.get(section)
        if not isinstance(table, dict):
            raise PolicyValuesError(f"Policy values file {path} is missing the [{section}] section.")
        for key, kind in keys.items():
            if key not in table:
                raise PolicyValuesError(f"Policy values file {path} is missing '{section}.{key}'.")
            _check(path, f"{section}.{key}", table[key], kind)
        values[section] = {key: table[key] for key in keys}
    return values


VALUES: dict[str, Any] = load()  # loaded once; an incomplete file fails here, at import


def value(section: str, key: str) -> Any:
    """One policy value. Rules call this when they decide, so they always use the loaded data."""
    return VALUES[section][key]


def version() -> str:
    """The version of the values in use; guards.record_action stores it with every action."""
    return VALUES["version"]
