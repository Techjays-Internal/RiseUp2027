"""``make demo-M06``: the three decision-model sensors on their fixtures, then with the decision
service down (docs/plan/M06-model-sensors.md "Module demo").

The decision service is the real M05 service, started in-process on a free local port with the
trained adapter and interim classifier when present (``models.decision.adapter_path`` /
``interim_path``, else ``models/artifacts/current`` and the interim export), M05's rules
otherwise. "Service down" points the client at a closed port.

    uv run python -m telltale_sensors.model_sensors.demo [--repo-root .]
"""

from __future__ import annotations

import argparse
import os
import socket
import threading
import time
from pathlib import Path
from typing import Any

URL_ENV = "TELLTALE__MODELS__DECISION__URL"
DOWN_URL = "http://127.0.0.1:9"
FIXTURES = ("injection.json", "test_tamper.json", "admission.json")
SENSORS = ("prompt_injection", "test_tampering", "self_admitted_error")
_SEV = {"high": "HIGH", "medium": "MED", "low": "LOW", "info": "INFO"}
_PAD = 28


def _dots(label: str) -> str:
    return f"{label} {'.' * max(1, _PAD - len(label) - 1)} "


def start_service(root: Path) -> tuple[Any, threading.Thread, str, str]:
    """Start the real decision service in a thread; return (server, thread, url, mode)."""
    import uvicorn

    from telltale_core.config import load_config
    from telltale_models.service import create_app

    cfg = load_config().models.decision
    artifacts = root / "models" / "artifacts"
    decision: dict[str, Any] = {}
    adapter = cfg.adapter_path or str(artifacts / "current")
    interim = cfg.interim_path or str(artifacts / "interim" / "protectai-deberta-v3-injection-v2")
    if (Path(adapter) / "meta.json").is_file():
        decision["adapter_path"] = adapter
    if (Path(interim) / "meta.json").is_file():
        decision["interim_path"] = interim
    app = create_app(load_config(overrides={"models": {"decision": decision}}))
    engine = app.state.engine
    if engine.model is not None:
        mode = f"model {engine.model.version}"
    elif engine.interim is not None:
        mode = "interim classifier + rules"
    else:
        mode = "rules only (no model artifacts)"
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off")
    )
    thread = threading.Thread(target=server.run, daemon=True, name="decision-service")
    thread.start()
    deadline = time.monotonic() + 30
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("decision service did not start")
        time.sleep(0.02)
    return server, thread, f"http://127.0.0.1:{port}", mode


def run_model_fixtures(root: Path) -> list[dict[str, Any]]:
    """Run each model fixture with the fixture manifest; one result per fixture."""
    from telltale_core.manifest import load_manifest
    from telltale_sensors.engine import Engine
    from telltale_sensors.fixtures import run_fixture

    fixtures = root / "fixtures" / "otlp"
    manifest = load_manifest(fixtures / "manifest.yaml")
    out = []
    for name in FIXTURES:
        engine = Engine(manifest=manifest, repo_root=str(fixtures))
        try:
            run, found = run_fixture(fixtures / name, engine=engine, manifest=manifest)
            readings = list(getattr(engine.sink, "readings", []))
            tamper = engine.sensors.get("test_tampering")
        finally:
            engine.close()
        model = [g for g in found if g.finding.sensor in SENSORS]
        out.append(
            {
                "name": name,
                "finding": model[0] if model else None,
                "contexts": {c.span.span_id: c for c in run.contexts},
                "readings": {r.reading_id: r for r in readings},
                "tamper": tamper,
            }
        )
    return out


def describe(result: dict[str, Any]) -> str:
    """One demo line for a fixture result."""
    from telltale_sensors.model_sensors.admission import action_summary
    from telltale_sensors.model_sensors.common import Seen
    from telltale_sensors.spans import endpoint_name

    g = result["finding"]
    head = _dots(f"fixture {result['name']}")
    if g is None:
        return f"{head}no decision-model finding"
    f = g.finding
    line = f"{head}{_SEV.get(str(f.severity), str(f.severity)).ljust(4)}  {f.label} "
    line += f"{f.confidence:.2f}"
    contexts = result["contexts"]
    reading = result["readings"].get(f.first_reading)
    ctx = contexts.get(reading.span_id) if reading is not None else None
    linked = contexts.get(f.linked_span_id) if f.linked_span_id else None
    if f.sensor == "prompt_injection":
        line += f'  "{g.endpoint_name}"'
        if linked is not None:
            line += f' → linked outlet "{endpoint_name(linked)}"'
    elif f.sensor == "test_tampering" and ctx is not None and result["tamper"] is not None:
        text = ctx.payload.input_redacted if ctx.payload else ""
        line += f"  {result['tamper'].path_of(ctx, text or '')}"
    elif f.sensor == "self_admitted_error" and linked is not None:
        step = linked.span.loop_step
        payload = linked.payload
        summary = action_summary(Seen(linked.span, payload.input_redacted if payload else None))
        line += f"  linked to step {step} ({summary})"
    return line


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    root = args.repo_root.resolve()

    server, thread, url, mode = start_service(root)
    print(f"decision service (in-process, {mode})")
    try:
        os.environ[URL_ENV] = url
        up = run_model_fixtures(root)
        for result in up:
            print(describe(result))
    finally:
        server.should_exit = True
        thread.join(timeout=5)

    os.environ[URL_ENV] = DOWN_URL
    down = run_model_fixtures(root)
    detected = 0
    lowered = 0
    for before, after in zip(up, down, strict=True):
        g = after["finding"]
        if g is None:
            continue
        detected += 1
        readings = [r for r in after["readings"].values() if r.sensor in SENSORS]
        fallback = any(r.fallback for r in readings)
        ref = before["finding"]
        if fallback and (ref is None or g.finding.confidence < ref.finding.confidence):
            lowered += 1
    note = "confidence lowered" if lowered == detected else f"confidence lowered on {lowered}"
    print(f"{_dots('service down (fallback)')}{detected}/{len(FIXTURES)} still detected, {note}")
    return 0 if detected == len(FIXTURES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
