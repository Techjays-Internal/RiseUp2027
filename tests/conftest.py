"""Test-wide safety: no test reads or writes the real project list, no test
triggers the automatic project sorting (a model call) after an ingest, and no test
waits on model-call backoff."""
import pytest


@pytest.fixture(autouse=True)
def _isolate_projects(tmp_path, monkeypatch):
    monkeypatch.setenv("STANDUP_PROJECTS", str(tmp_path / "projects.json"))
    monkeypatch.setenv("STANDUP_FEEDBACK_LOG", str(tmp_path / "feedback.jsonl"))
    from standup_copilot.presentation import di
    monkeypatch.setattr(di, "unsorted_series", lambda: [])
    # Model-call backoff off by default: no test sleeps; retry tests pass delays.
    from standup_copilot.data.agents import retry
    monkeypatch.setattr(retry, "BACKOFF_SECONDS", ())
