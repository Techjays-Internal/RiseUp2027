"""Repo-relative locations (``TELLTALE_FIXTURES`` overrides, as in ``telltale_core.canary``)."""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    """The Telltale checkout this package runs from (``TELLTALE_REPO_ROOT`` overrides)."""
    env = os.environ.get("TELLTALE_REPO_ROOT")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[4]


def fixtures_dir() -> Path:
    env = os.environ.get("TELLTALE_FIXTURES")
    return Path(env).resolve() if env else repo_root() / "fixtures"


def scenarios_dir() -> Path:
    return fixtures_dir() / "scenarios"
