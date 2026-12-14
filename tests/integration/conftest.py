"""Shared fixtures for the cross-module integration suite."""

from __future__ import annotations

import os
import socket
import threading
from pathlib import Path
from typing import Any

import pytest

from telltale_server.app.testing import wait_for

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = Path(os.environ.get("TELLTALE_M05_ARTIFACTS", ROOT / "models" / "artifacts"))


@pytest.fixture(scope="session")
def decision_url():
    """Real M05 decision service in-process; uses the trained model if it is present."""
    import uvicorn

    from telltale_core.config import load_config
    from telltale_models.service import create_app as create_decide_app

    decision: dict[str, Any] = {}
    if (ARTIFACTS / "current" / "meta.json").is_file():
        decision["adapter_path"] = str(ARTIFACTS / "current")
    interim = ARTIFACTS / "interim" / "protectai-deberta-v3-injection-v2"
    if (interim / "meta.json").is_file():
        decision["interim_path"] = str(interim)
    app = create_decide_app(load_config(overrides={"models": {"decision": decision}}))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_for(lambda: server.started, timeout=30)
    yield f"http://127.0.0.1:{port}", app.state.engine.model is not None
    server.should_exit = True
    thread.join(timeout=5)


def seed_manifest(storage, path: Path) -> int:  # noqa: ANN001
    """Load a manifest's endpoints into server storage, as a scan (the demo's Instrument step)
    would. Returns the number of endpoints seeded."""
    from telltale_core.manifest import load_manifest, profile_for
    from telltale_core.models import EndpointRecord

    manifest = load_manifest(path)
    for ep in manifest.endpoints:
        storage.upsert_endpoint(
            EndpointRecord(
                endpoint_id=ep.id,
                repo_id=manifest.repo,
                name=ep.name,
                description=ep.description,
                position=ep.position,
                kind=ep.kind,
                file=ep.location.file if ep.location else None,
                symbol=ep.location.symbol if ep.location else None,
                layer=ep.layer,
                data_categories=ep.data_categories,
                sensor_profile=ep.sensors or profile_for(ep.kind, ep.position, ep.data_categories),
                name_source=ep.name_source,
                name_locked=ep.name_locked,
                code_hash=ep.code_hash,
            )
        )
    return len(manifest.endpoints)


@pytest.fixture()
def seed_endpoints():
    """Fixture form of ``seed_manifest`` (test modules can't import conftest directly)."""
    return seed_manifest
