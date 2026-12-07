"""Load canary fixtures (fake secrets in real formats) from ``fixtures/canary/``.

Canary values are stored in two parts and joined here (DECISIONS.md M00-Q1), so no full
key-shaped string is committed. Use them in tests only.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from ruamel.yaml import YAML


def canary_dir() -> Path:
    """``$TELLTALE_FIXTURES/canary`` if set, else ``<repo>/fixtures/canary``."""
    env = os.environ.get("TELLTALE_FIXTURES")
    if env:
        return Path(env) / "canary"
    return Path(__file__).resolve().parents[3] / "fixtures" / "canary"


def _load(name: str) -> dict:
    return YAML(typ="safe").load((canary_dir() / name).read_text(encoding="utf-8"))


def _join(entries: list[dict]) -> dict[str, str]:
    return {e["type"]: "".join(e["parts"]) for e in entries}


@lru_cache(maxsize=1)
def load_canaries() -> dict[str, str]:
    """Canary secret per type: ``{"aws_access_key": "AKIA...", ...}``."""
    return _join(_load("secrets.yaml")["canaries"])


@lru_cache(maxsize=1)
def load_examples() -> dict[str, str]:
    """Public documentation example keys (allowlisted by the secret-leak sensor)."""
    return _join(_load("secrets.yaml").get("examples", []))


@lru_cache(maxsize=1)
def load_clean() -> dict[str, list[str]]:
    """Look-alike non-secrets grouped by kind (uuids, git_shas, base64_images, ...)."""
    data = _load("clean.yaml")
    return {k: list(v) for k, v in data.items() if isinstance(v, list)}
