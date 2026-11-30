import pytest


@pytest.fixture(autouse=True)
def hermetic(tmp_path, monkeypatch):
    """Tests never use the real .env settings: no model, no WhatsApp sends, no secrets,
    and traces go to a temp file."""
    for var in ("LLM_BASE_URL", "WHATSAPP_TOKEN", "WHATSAPP_APP_SECRET", "SUKHAMANO_ADMIN_TOKEN",
                "SUKHAMANO_READER"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SUKHAMANO_TRACE_FILE", str(tmp_path / "trace.jsonl"))
    monkeypatch.setenv("SUKHAMANO_CLAUDE_CLI", "off")  # never call the real claude command in tests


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
    from sukhamano import llm

    llm.USED.clear()
