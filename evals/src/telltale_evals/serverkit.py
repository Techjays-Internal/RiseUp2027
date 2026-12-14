"""Drive the real Telltale server (M09: ingest + workers + REST + SSE) from evals."""

from __future__ import annotations

import contextlib
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from telltale_server.app.main import create_app
from telltale_server.app.testing import LiveServer, drained, settings_for, wait_for


@dataclass
class Srv:
    live: LiveServer
    db: Path

    @property
    def url(self) -> str:
        return self.live.url

    @property
    def app(self) -> Any:
        return self.live.app

    @property
    def storage(self) -> Any:
        return self.app.state.rt.storage

    def drain(self, timeout: float = 60.0) -> None:
        wait_for(lambda: drained(self.app), timeout=timeout, interval=0.05)

    def counts(self) -> dict[str, int]:
        return dict(self.storage.counts())


@contextlib.contextmanager
def live_server(decide_url: str, *, workers: int = 2, db: Path | None = None) -> Iterator[Srv]:
    """A throwaway server on a temp DuckDB, its sensors calling ``decide_url``."""
    with tempfile.TemporaryDirectory(prefix="tt-eval-") as tmp:
        path = db or Path(tmp) / "eval.duckdb"
        settings = settings_for(
            path,
            extra={"models": {"decision": {"url": decide_url, "timeout_s": 5.0}}},
            workers=workers,
        )
        with LiveServer(create_app(settings)) as live:
            yield Srv(live, path)


def seed_manifest(storage: Any, path: Path) -> int:
    """Load a manifest's endpoints into storage, as the demo's Instrument step (scan) would."""
    from telltale_core.manifest import load_manifest, profile_for  # noqa: PLC0415
    from telltale_core.models import EndpointRecord  # noqa: PLC0415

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
