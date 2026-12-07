"""Real services the suites drive in-process: the M05 decision service (trained model when
present) and helpers to point the sensors' ``DecideClient`` at it or at a closed port."""

from __future__ import annotations

import contextlib
import json
import os
import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from telltale_evals.suite import REPO_ROOT

ARTIFACTS = Path(os.environ.get("TELLTALE_M05_ARTIFACTS", REPO_ROOT / "models" / "artifacts"))
CURRENT = ARTIFACTS / "current"
INTERIM = ARTIFACTS / "interim" / "protectai-deberta-v3-injection-v2"
URL_ENV = "TELLTALE__MODELS__DECISION__URL"
DOWN_URL = "http://127.0.0.1:9"


@dataclass
class DecisionService:
    url: str
    model_version: str | None  # None = no trained model (rules / interim only)
    interim_version: str | None
    engine: Any


def model_version() -> str | None:
    meta = CURRENT / "meta.json"
    if not meta.is_file():
        return None
    return str(json.loads(meta.read_text(encoding="utf-8")).get("version"))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextlib.contextmanager
def decision_service(*, use_model: bool = True) -> Iterator[DecisionService]:
    """The real decision service (uvicorn, in a thread) for the duration of the block."""
    import uvicorn  # noqa: PLC0415

    from telltale_core.config import load_config  # noqa: PLC0415
    from telltale_models.service import create_app  # noqa: PLC0415

    decision: dict[str, Any] = {}
    if use_model and (CURRENT / "meta.json").is_file():
        decision["adapter_path"] = str(CURRENT.resolve())
    if use_model and (INTERIM / "meta.json").is_file():
        decision["interim_path"] = str(INTERIM)
    app = create_app(load_config(overrides={"models": {"decision": decision}}))
    engine = app.state.engine
    port = free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off")
    )
    thread = threading.Thread(target=server.run, daemon=True, name="eval-decision-service")
    thread.start()
    deadline = time.monotonic() + 60
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("decision service did not start")
        time.sleep(0.02)
    try:
        yield DecisionService(
            url=f"http://127.0.0.1:{port}",
            model_version=engine.model.version if engine.model is not None else None,
            interim_version=engine.interim.version if engine.interim is not None else None,
            engine=engine,
        )
    finally:
        server.should_exit = True
        thread.join(timeout=5)


@contextlib.contextmanager
def decide_url(url: str) -> Iterator[None]:
    """Point the sensors' ``DecideClient`` at ``url`` (env var), restoring it afterwards."""
    old = os.environ.get(URL_ENV)
    os.environ[URL_ENV] = url
    _reset_shared_clients()
    try:
        yield
    finally:
        if old is None:
            os.environ.pop(URL_ENV, None)
        else:
            os.environ[URL_ENV] = old
        _reset_shared_clients()


def _reset_shared_clients() -> None:
    """Model sensors cache one DecideClient per process; drop it when the URL changes."""
    try:
        from telltale_sensors.model_sensors import common  # noqa: PLC0415
    except ImportError:
        return
    for name in ("_SHARED", "_shared", "_CLIENT", "_client_cache"):
        cache = getattr(common, name, None)
        if isinstance(cache, dict):
            cache.clear()
    fn = getattr(common, "shared_client", None)
    if fn is not None and hasattr(fn, "cache_clear"):
        fn.cache_clear()
