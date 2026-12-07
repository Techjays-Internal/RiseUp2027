"""Offline test setup: no model calls, no writes to the real data/ or traces/ folders."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import core, tools  # noqa: E402


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "REMINDERS_FILE", tmp_path / "reminders.json")
    monkeypatch.setattr(core, "TRACES", tmp_path / "traces")
    for var in ("INBOXGUARD_FAULT", "INBOXGUARD_DISABLE", "INBOXGUARD_MAX_COST_USD"):
        monkeypatch.delenv(var, raising=False)
    return tmp_path
