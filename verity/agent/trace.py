"""One JSON line per event, so every run can be replayed and costed."""
import json
import os
import time
from pathlib import Path


class Tracer:
    def __init__(self, path: Path, on_event=None):
        self.path = path
        self._on_event = on_event  # e.g. the CLI's live step printing
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Traces hold company documents and owner answers: owner-only permissions.
        self._f = os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w")
        self._t0 = time.perf_counter()

    def event(self, type: str, **data) -> None:
        rec = {"type": type, "t_ms": int((time.perf_counter() - self._t0) * 1000), **data}
        self._f.write(json.dumps(rec, default=str) + "\n")
        self._f.flush()
        if self._on_event:
            self._on_event(rec)

    def close(self) -> None:
        self._f.close()
