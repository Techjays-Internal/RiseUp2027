"""Fixtures for M13 scenario-run tests: a real server app with the real demo actions."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from telltale_server.app import create_app
from telltale_server.app.testing import down_decide_client
from telltale_server.demo.testing import demo_settings

ROOT = Path(__file__).resolve().parents[4]


def require_source(target: str) -> None:
    from telltale_server.scenarios.targets import load_registry

    t = load_registry().get(target)
    if not t.local and t.type != "claude-code" and not t.src_dir().is_dir():
        pytest.skip(f"{target} source not fetched: uv run python scripts/fetch_targets.py {target}")


@pytest.fixture()
def make_client(tmp_path: Path) -> Iterator[Callable[..., TestClient]]:
    clients: list[TestClient] = []

    def make(**demo: Any) -> TestClient:
        settings = demo_settings(tmp_path, f"demo{len(clients)}", **demo)
        client = TestClient(create_app(settings, decide=down_decide_client(settings)))
        client.__enter__()
        clients.append(client)
        return client

    yield make
    for c in clients:
        c.__exit__(None, None, None)
