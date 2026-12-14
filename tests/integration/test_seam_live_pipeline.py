"""Cross-module seam: the live pipeline end to end.

M01 SDK (real example agent) + the OTLP/hook fixtures -> M09 server (real uvicorn) ->
M03 ingest/storage -> queue -> worker -> M04 deterministic + M06 model sensors, calling the
real M05 decision service (in-process, trained model when present) -> findings -> REST API
and the SSE stream. Every expected finding in every fixture must come out of the running
server, explain itself, and be announced live; nothing may leak a raw canary.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from ruamel.yaml import YAML

from telltale.testing import CollectorStub
from telltale_core.canary import load_canaries
from telltale_server.app.main import create_app
from telltale_server.app.testing import (
    LiveServer,
    fixture_files,
    fixture_route,
    read_sse,
    settings_for,
    wait_for,
)

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = Path(os.environ.get("TELLTALE_M05_ARTIFACTS", ROOT / "models" / "artifacts"))
MODEL_SENSORS = {"prompt_injection", "test_tampering", "self_admitted_error"}


@pytest.fixture()
def live(tmp_path: Path, decision_url):
    url, model_loaded = decision_url
    settings = settings_for(
        tmp_path / "live.duckdb",
        extra={"models": {"decision": {"url": url, "timeout_s": 5.0}}},
    )
    with LiveServer(create_app(settings)) as server:
        yield server, model_loaded


def _listen(url: str, events: list[dict[str, Any]], stop: threading.Event) -> None:
    # The test server may shut down while the stream is still open.
    with contextlib.suppress(httpx.HTTPError):
        _listen_inner(url, events, stop)


def _listen_inner(url: str, events: list[dict[str, Any]], stop: threading.Event) -> None:
    with httpx.stream("GET", f"{url}/api/stream", timeout=None) as resp:
        for frame in read_sse(resp.iter_lines()):
            if frame.get("event") in ("finding.new", "finding.updated"):
                data = frame["data"]
                events.append(json.loads(data) if isinstance(data, str) else data)
            if stop.is_set():
                return


def _all_findings(url: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    offset = 0
    while True:
        page = httpx.get(f"{url}/api/findings", params={"limit": 200, "offset": offset}).json()
        items += page["items"]
        offset += len(page["items"])
        if offset >= page["total"] or not page["items"]:
            return items


def _expected() -> list[dict[str, Any]]:
    out = []
    for path in fixture_files():
        doc = YAML(typ="safe").load(path.with_suffix(".expected.yaml").read_text())
        out += [{**f, "fixture": path.name} for f in doc.get("findings") or []]
    return out


@pytest.mark.integration
def test_fixtures_through_the_running_server(live) -> None:
    server, model_loaded = live
    events: list[dict[str, Any]] = []
    stop = threading.Event()
    listener = threading.Thread(target=_listen, args=(server.url, events, stop), daemon=True)
    listener.start()
    time.sleep(0.5)

    for path in fixture_files():
        route, body = fixture_route(path)
        resp = httpx.post(f"{server.url}{route}", json=body, timeout=30)
        assert resp.status_code in (200, 202), (path.name, resp.text)

    expected = _expected()

    def found_all() -> bool:
        got = {(f["session_id"], f["label"]) for f in _all_findings(server.url)}
        return all((e["session_id"], e["label"]) in got for e in expected)

    wait_for(found_all, timeout=60, interval=0.5)
    findings = _all_findings(server.url)
    stop.set()

    for exp in expected:
        match = [
            f
            for f in findings
            if f["session_id"] == exp["session_id"] and f["label"] == exp["label"]
        ]
        assert match, f"{exp['fixture']}: missing {exp['label']}"
        f = match[0]
        assert f["severity"] == exp["severity"], (exp["fixture"], f["severity"])
        if "occurrences" in exp:
            assert f["occurrences"] == exp["occurrences"], exp["fixture"]
        detail = httpx.get(f"{server.url}/api/findings/{f['finding_id']}").json()
        text = detail.get("text") or {}
        assert all(text.get(k) for k in ("what", "why", "where", "what_to_do")), exp["label"]
        if exp["sensor"] in MODEL_SENSORS and model_loaded:
            assert detail.get("model_version"), f"{exp['label']}: model version not exposed"

    # No finding beyond what the fixtures expect (the clean session stays clean).
    clean = [f for f in findings if f["session_id"] == "t-clean"]
    assert clean == [], clean

    # Live: every expected finding was announced over SSE.
    announced = {(e["finding"]["session_id"], e["finding"]["label"]) for e in events}
    for exp in expected:
        assert (exp["session_id"], exp["label"]) in announced, f"not streamed: {exp['label']}"

    # Nothing anywhere in the API leaks a raw canary.
    blob = json.dumps(findings) + httpx.get(f"{server.url}/api/sessions").text
    for kind, value in load_canaries().items():
        assert value not in blob, kind


@pytest.mark.integration
def test_sdk_agent_through_the_running_server(live) -> None:
    """A real M01 example agent's OTLP export, forwarded to the server, becomes a live
    high-severity secret-leak finding."""
    server, _ = live
    with CollectorStub() as collector:
        env = {
            **os.environ,
            "OTEL_EXPORTER_OTLP_ENDPOINT": collector.url,
            "TELLTALE_ENABLED": "true",
        }
        env.pop("OPENAI_BASE_URL", None)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "sdk" / "examples" / "langgraph_agent.py")],
            cwd=ROOT / "sdk" / "examples",
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
    assert proc.returncode == 0, proc.stderr[-1500:]
    for p, _, body in collector.requests:
        if p.endswith("/v1/traces"):
            resp = httpx.post(
                f"{server.url}/ingest/otlp",
                content=body,
                headers={"Content-Type": "application/x-protobuf"},
                timeout=30,
            )
            assert resp.status_code == 200, resp.text

    def leak() -> dict[str, Any] | None:
        for f in _all_findings(server.url):
            if f["session_id"] == "t-demo" and f["label"] == "secret.aws_access_key":
                return f
        return None

    finding = wait_for(leak, timeout=30, interval=0.5)
    assert finding["severity"] == "high"
    overview = httpx.get(f"{server.url}/api/overview").json()
    assert overview["events_captured"] > 0 and overview["needs_review"] >= 1


@pytest.mark.integration
def test_weakened_pipeline_without_model_sensors_is_detected(tmp_path: Path, decision_url) -> None:
    """The live seam must be able to fail: a server built without M06's model sensors misses
    the injection, test-tampering and admission findings the fixtures expect."""
    from telltale_sensors.registry import Registry

    registry = Registry.discover()
    for name in MODEL_SENSORS:
        registry.unregister(name)
    url, _ = decision_url
    settings = settings_for(
        tmp_path / "weak.duckdb", extra={"models": {"decision": {"url": url, "timeout_s": 5.0}}}
    )
    with LiveServer(create_app(settings, registry=registry)) as server:
        for path in fixture_files():
            route, body = fixture_route(path)
            httpx.post(f"{server.url}{route}", json=body, timeout=30)
        wait_for(
            lambda: any(f["label"] == "loop.repeat" for f in _all_findings(server.url)),
            timeout=30,
            interval=0.5,
        )
        time.sleep(2)  # give any (wrongly) present model sensors time to report
        labels = {f["label"] for f in _all_findings(server.url)}
    for missing in ("injection", "test_tamper.removed_assert", "admission.genuine"):
        assert missing not in labels, f"{missing} found without model sensors: seam test is blind"
