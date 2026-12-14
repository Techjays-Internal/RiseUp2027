"""Shared fixtures for M02 tests (unit: in-process; integration: real LiteLLM process)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from starlette.testclient import TestClient

from telltale_proxy import mock_upstream
from telltale_proxy.redaction import default_allowlist
from telltale_proxy.testing import MOCK_BASE, MOCK_KEYS
from telltale_proxy.upstream import UpstreamConfig, create_app


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No developer env or telltale.config.yaml leaks into tests."""
    import os

    for name in list(os.environ):
        if name.startswith("TELLTALE") or name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
            monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def mock_app():
    return mock_upstream.create_app()


@pytest.fixture
def make_upstream(mock_app) -> Iterator[Callable[..., TestClient]]:
    """Factory: an in-process cassette upstream whose provider is the mock app."""
    clients: list[TestClient] = []

    def factory(mode: str, cassette: Path | None = None, **kw: Any) -> TestClient:
        cfg = UpstreamConfig(
            mode=mode,
            cassette=cassette,
            provider_bases={"anthropic": MOCK_BASE, "openai": f"{MOCK_BASE}/v1"},
            provider_keys=kw.pop("provider_keys", dict(MOCK_KEYS)),
            transport=kw.pop("transport", httpx.ASGITransport(app=mock_app)),
            allowlist=kw.pop("allowlist", default_allowlist()),
            **kw,
        )
        client = TestClient(create_app(cfg))
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for c in clients:
        c.__exit__(None, None, None)
