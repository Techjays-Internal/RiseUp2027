"""Settings come from environment variables, optionally loaded from a .env file.

Nothing here is a secret default: the fallback values point at a local
SubAPI gateway (https://github.com/arjun-techjays/subAPI), which needs no key.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path | None = None) -> None:
    """Read KEY=VALUE lines from .env without overriding real environment variables."""
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_key: str
    model: str
    db_path: Path
    max_steps: int
    timeout_s: float
    trace_dir: Path


def get_settings() -> Settings:
    load_env()
    return Settings(
        base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1").rstrip("/"),
        api_key=os.getenv("OPENAI_API_KEY", "local-dev"),
        model=os.getenv("OPENAI_MODEL", "claude"),
        db_path=Path(os.getenv("FINANCE_DB", str(ROOT / "finance.db"))),
        max_steps=int(os.getenv("FINANCE_MAX_STEPS", "8")),
        timeout_s=float(os.getenv("FINANCE_TIMEOUT_S", "150")),
        trace_dir=Path(os.getenv("FINANCE_TRACE_DIR", str(ROOT / "traces"))),
    )
