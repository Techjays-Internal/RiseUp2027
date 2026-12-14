"""Shared fixtures for the SDK tests (M01)."""

from __future__ import annotations

import importlib.util
import sys
import textwrap
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from telltale.testing import MockModelServer, reset

ENV_VARS = [
    "TELLTALE_ENABLED",
    "TELLTALE_SESSION_ID",
    "TELLTALE_COMMIT",
    "TELLTALE_PAYLOAD_MAX_KB",
    "TELLTALE_CONFIG",
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
    "OTEL_EXPORTER_OTLP_TIMEOUT",
    "traceparent",
    "tracestate",
]


@pytest.fixture(autouse=True)
def clean_sdk(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """Fresh SDK + OTel globals, clean env, cwd in a temp dir (no stray config/git)."""
    for var in ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    for key in list(__import__("os").environ):
        if key.startswith("TELLTALE__"):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("TELLTALE_COMMIT", "testsha")
    monkeypatch.chdir(tmp_path)
    reset()
    yield
    reset()


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def mock_server() -> Iterator[MockModelServer]:
    with MockModelServer() as srv:
        yield srv


MANIFEST = """\
version: 1
repo: test-agent
session: {{ source: langgraph.thread_id }}
endpoints:
{endpoints}
"""


def endpoint_yaml(ep_id: str, name: str, kind: str, file: str, symbol: str) -> str:
    position = "outlet"
    return textwrap.indent(
        textwrap.dedent(
            f"""\
            - id: {ep_id}
              name: "{name}"
              position: {position}
              kind: {kind}
              location: {{ file: {file}, symbol: {symbol} }}
            """
        ),
        "  ",
    )


@pytest.fixture
def make_repo(tmp_path: Path) -> Callable[..., Path]:
    """Create ``tmp/repo`` with a manifest and source files; returns the repo root."""

    def make(
        files: dict[str, str], endpoints: list[tuple[str, str, str, str, str]] | None = None
    ) -> Path:
        root = tmp_path / "repo"
        root.mkdir(exist_ok=True)
        for rel, src in files.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(textwrap.dedent(src))
        if endpoints is not None:
            body = "".join(endpoint_yaml(*e) for e in endpoints) or "  []\n"
            text = MANIFEST.format(endpoints=body.rstrip("\n"))
            if not endpoints:
                text = text.replace("endpoints:\n  []", "endpoints: []")
            (root / "telltale.yaml").write_text(text)
        return root

    return make


@pytest.fixture
def load_module() -> Callable[[Path], ModuleType]:
    """Import a source file under a unique module name (real file path in frames)."""

    def load(path: Path) -> ModuleType:
        name = f"tt_test_{path.stem}_{uuid.uuid4().hex[:8]}"
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module

    return load
