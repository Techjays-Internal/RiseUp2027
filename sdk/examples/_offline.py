"""Shared bits for the example agents: offline mock model server and Telltale start-up.

Examples run fully offline: when ``OPENAI_BASE_URL`` is not set, a ``telltale.testing``
mock model server is started in-process with scripted replies.
"""

from __future__ import annotations

import os
from pathlib import Path

import telltale
from telltale.testing import MockModelServer, Reply

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "telltale.yaml"


def start(service: str, replies: list[Reply]) -> tuple[str, MockModelServer | None]:
    """Init Telltale for this example and return ``(openai_base_url, server_or_None)``."""
    telltale.init(service=service, manifest=MANIFEST)
    if os.environ.get("OPENAI_BASE_URL"):
        return os.environ["OPENAI_BASE_URL"], None
    server = MockModelServer().start()
    server.script(*replies)
    return server.openai_base_url, server


def stop(server: MockModelServer | None) -> None:
    telltale.shutdown()  # flush spans before exit
    if server is not None:
        server.stop()
