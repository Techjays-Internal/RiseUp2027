"""JSONL run trace: one line per event (model call, tool call, run start/end)."""
from __future__ import annotations

import json
import pathlib
import time
import uuid
from datetime import datetime, timezone

TRACES = pathlib.Path(__file__).resolve().parents[1] / "traces"


class Trace:
    def __init__(self, run_id: str | None = None, directory: pathlib.Path | None = None):
        self.run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
        directory = directory or TRACES
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / f"{self.run_id}.jsonl"
        self.events: list[dict] = []

    def log(self, type_: str, **fields) -> dict:
        ev = {"t": datetime.now(timezone.utc).isoformat(), "run_id": self.run_id, "type": type_, **fields}
        self.events.append(ev)
        with self.path.open("a") as f:
            f.write(json.dumps(ev, default=str) + "\n")
        return ev


class Timer:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.ms = round((time.perf_counter() - self.t0) * 1000, 1)
