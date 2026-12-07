import os
import tempfile

import pytest

# Set before any test module imports sukhamano.runtime, which opens the database at import:
# tests never touch the real sukhamano.db.
os.environ["SUKHAMANO_DB"] = os.path.join(tempfile.mkdtemp(prefix="sukhamano-test-"), "sukhamano.db")


@pytest.fixture(autouse=True)
def hermetic(tmp_path, monkeypatch):
    """Tests never use the real .env settings: no model, no WhatsApp sends, no secrets,
    and traces go to a temp file."""
    # runtime.py loads the real .env on import, so clear everything it may bring in: model, WhatsApp
    # credentials, and the real household names and phone numbers.
    for var in ("LLM_BASE_URL", "WHATSAPP_TOKEN", "WHATSAPP_APP_SECRET", "SUKHAMANO_ADMIN_TOKEN",
                "SUKHAMANO_READER", "WHATSAPP_PHONE_NUMBER_ID", "ELDER_PHONE", "FAMILY_PHONE",
                "ELDER_NAME", "FAMILY_NAME", "SCHEDULE_ENABLED"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SUKHAMANO_TRACE_FILE", str(tmp_path / "trace.jsonl"))
    monkeypatch.setenv("SUKHAMANO_CLAUDE_CLI", "off")  # never call the real claude command in tests
    # scripted fake models answer Q&A only; a classifier test turns the answer classifier back on
    monkeypatch.setenv("SUKHAMANO_GUARD_CLASSIFIER", "off")


@pytest.fixture(autouse=True)
def no_dotenv(monkeypatch):
    """The CLI calls load_dotenv(); in tests it must not bring the real .env back."""
    import dotenv

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)


@pytest.fixture(autouse=True)
def unmuted(monkeypatch):
    """The CLI mutes all sends for its own process; tests start with nothing muted."""
    from sukhamano import graph

    monkeypatch.setattr(graph, "MUTED_ROLES", set())


@pytest.fixture(autouse=True)
def fresh_usage():
    from sukhamano import llm, trace

    llm.USED.clear()
    trace._cost.set(None)  # no run cost carried over from an earlier test (the cost cap reads it)


@pytest.fixture(autouse=True)
def live_thread():
    """A simulation test sets runtime's active thread; put it back to live after every test."""
    yield
    import sys

    runtime = sys.modules.get("sukhamano.runtime")
    if runtime is not None:
        runtime._sim_thread = runtime.LIVE_THREAD
