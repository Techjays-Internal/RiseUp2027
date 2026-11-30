"""Vercel Python serverless entry — serves the FastAPI backend.

@vercel/python detects the module-level ASGI `app` and handles all `/api/*`
requests (routed here by vercel.json). The backend code lives in ../backend
(bundled via vercel.json includeFiles). The SQLite DB is pointed at /tmp —
the only writable path on Vercel — and reseeded deterministically on cold
start (app/main.py startup hook), which is fine because the data is synthetic.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
os.environ.setdefault("COVERAGE_DB_PATH", "/tmp/coverage.db")

from app.main import app  # noqa: E402

# Seed at cold-start import — belt-and-braces in case the ASGI startup event
# doesn't fire under Vercel's Python runtime.
from app.coverage.seed import ensure_seeded  # noqa: E402

ensure_seeded()

__all__ = ["app"]
