import pytest


@pytest.fixture(autouse=True)
def _no_real_backoff(monkeypatch):
    """Tests never wait for real backoff; tests that check the waits patch the sleep themselves."""
    monkeypatch.setattr("agent.pai_engine.RETRY_INITIAL_DELAY_S", 0.0)
