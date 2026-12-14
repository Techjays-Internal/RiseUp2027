"""Shared fixtures for the M06 decision-model sensor tests.

The decision service is the REAL M05 service (``telltale_models.service.create_app``) served
in-process by uvicorn on a free local port, and the sensors talk to it through the real
``DecideClient`` (URL from ``TELLTALE__MODELS__DECISION__URL``). The service loads the trained
adapter (``models/artifacts/current``) and the interim injection classifier when they are
present, and answers with M05's rules otherwise (fresh clone / CI). Tests that depend on the
trained model's judgement use the ``model`` fixture and skip without the artifacts.

"Service down" is the only stub: the URL points at a closed port (``127.0.0.1:9``).
"""

from __future__ import annotations

import os
import socket
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from telltale_core.manifest import Manifest, load_manifest
from telltale_core.models import Reading, SensorContext
from telltale_sensors.engine import Engine
from telltale_sensors.fixtures import run_fixture

ROOT = Path(__file__).resolve().parents[4]
FIXTURES = ROOT / "fixtures" / "otlp"
MANIFEST = FIXTURES / "manifest.yaml"
# Same override as M05's tests: point at another artifacts dir (or a missing one for rules).
ARTIFACTS = Path(os.environ.get("TELLTALE_M05_ARTIFACTS", ROOT / "models" / "artifacts"))
CURRENT = ARTIFACTS / "current"
INTERIM = ARTIFACTS / "interim" / "protectai-deberta-v3-injection-v2"
DOWN_URL = "http://127.0.0.1:9"
URL_ENV = "TELLTALE__MODELS__DECISION__URL"
MODEL_SENSORS = ("prompt_injection", "test_tampering", "self_admitted_error")


@dataclass
class Service:
    url: str
    model_loaded: bool
    interim_loaded: bool
    model_version: str | None


@pytest.fixture(scope="session")
def decision_service():
    """The real decision service (M05), in-process, for the whole test session."""
    import uvicorn

    from telltale_core.config import load_config
    from telltale_models.service import create_app

    decision: dict[str, Any] = {}
    if (CURRENT / "meta.json").is_file():
        decision["adapter_path"] = str(CURRENT)
    if (INTERIM / "meta.json").is_file():
        decision["interim_path"] = str(INTERIM)
    settings = load_config(overrides={"models": {"decision": decision}})
    app = create_app(settings)
    engine = app.state.engine
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off")
    )
    thread = threading.Thread(target=server.run, daemon=True, name="decision-service")
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            pytest.fail("decision service did not start")
        time.sleep(0.02)
    yield Service(
        url=f"http://127.0.0.1:{port}",
        model_loaded=engine.model is not None,
        interim_loaded=engine.interim is not None,
        model_version=engine.model.version if engine.model is not None else None,
    )
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def service(decision_service: Service, monkeypatch: pytest.MonkeyPatch) -> Service:
    """Point the sensors' DecideClient at the running decision service."""
    monkeypatch.setenv(URL_ENV, decision_service.url)
    return decision_service


@pytest.fixture
def model(service: Service) -> Service:
    """The service with the trained Telltale model loaded (skip without the artifacts)."""
    if not service.model_loaded:
        pytest.skip(f"trained decision model not present at {CURRENT} (see models/README.md)")
    return service


@pytest.fixture
def service_down(monkeypatch: pytest.MonkeyPatch) -> str:
    """The decision service is unreachable (closed port): sensors must use the rule fallback."""
    monkeypatch.setenv(URL_ENV, DOWN_URL)
    return DOWN_URL


@dataclass
class Calls:
    """Calls the sensors made to the real ``DecideClient.decide_batch``."""

    batches: list[list[tuple[str, str, Any]]] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.batches)

    def questions(self) -> Counter[str]:
        return Counter(q for batch in self.batches for q, _c, _e in batch)


@pytest.fixture
def decide_calls(monkeypatch: pytest.MonkeyPatch) -> Calls:
    """Count every ``decide_batch`` call (the real client still does the work)."""
    from telltale_models.client import DecideClient

    calls = Calls()
    original = DecideClient.decide_batch

    def counting(self, items):
        calls.batches.append(list(items))
        return original(self, items)

    monkeypatch.setattr(DecideClient, "decide_batch", counting)
    return calls


def fixture_manifest() -> Manifest:
    return load_manifest(MANIFEST)


def make_engine(manifest: Manifest | None = None) -> Engine:
    return Engine(manifest=manifest, repo_root=str(FIXTURES) if manifest else None)


def run_otlp(name: str, manifest: Manifest | None = None):
    """Run one OTLP fixture through a fresh engine; return (fixture run, findings, readings)."""
    man = manifest if manifest is not None else fixture_manifest()
    engine = make_engine(man)
    try:
        run, found = run_fixture(FIXTURES / name, engine=engine, manifest=man)
        return run, found, list(engine.sink.readings)
    finally:
        engine.close()


def model_readings(readings: list[Reading], sensor: str | None = None) -> list[Reading]:
    names = (sensor,) if sensor else MODEL_SENSORS
    return [r for r in readings if r.sensor in names and r.label != "sensor_error"]


def sense(engine: Engine, *contexts: SensorContext) -> list[Reading]:
    """Process contexts in order; return the readings of the last one."""
    out: list[Reading] = []
    for ctx in contexts:
        out = engine.process(ctx)
    return out


@pytest.fixture
def ms():
    """Helpers for the test modules (``--import-mode=importlib`` can't import conftest)."""
    from types import SimpleNamespace

    return SimpleNamespace(
        FIXTURES=FIXTURES,
        MANIFEST=MANIFEST,
        DOWN_URL=DOWN_URL,
        MODEL_SENSORS=MODEL_SENSORS,
        fixture_manifest=fixture_manifest,
        make_engine=make_engine,
        run_otlp=run_otlp,
        model_readings=model_readings,
        sense=sense,
    )
