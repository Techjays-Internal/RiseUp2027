"""Test helpers for the demo orchestrator (M13 tests and seams; never used at runtime)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from telltale_core.config import Settings
from telltale_server.app.testing import free_port, settings_for


def demo_settings(tmp: Path, name: str = "demo", *, extra: dict[str, Any] | None = None,
                  **demo: Any) -> Settings:  # fmt: skip
    """Throwaway server config with a demo work dir in ``tmp`` and runs on the host. Nothing
    listens on ``server.port``, so the scanner never posts to a real server."""
    sections = {"demo": {"work_dir": str(tmp / "work"), "runtime": "local", **demo}}
    for k, v in (extra or {}).items():
        sections[k] = {**sections.get(k, {}), **v}
    return settings_for(tmp / f"{name}.duckdb", port=free_port(), extra=sections)


def wait_job(client: Any, job_id: str, timeout: float = 60.0, base: str = "") -> dict[str, Any]:
    """Poll ``GET /api/demo/jobs/{id}`` until the job is no longer queued or running."""
    deadline = time.monotonic() + timeout
    job: dict[str, Any] = {}
    while time.monotonic() < deadline:
        job = client.get(f"{base}/api/demo/jobs/{job_id}").json()
        if job.get("status") not in ("queued", "running"):
            return job
        time.sleep(0.1)
    raise AssertionError(f"job {job_id} did not finish in {timeout}s: {job}")
