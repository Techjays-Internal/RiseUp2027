"""Settings, read from .env. No keys in code."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    base_url: str = os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1")
    api_key: str = os.getenv("OPENAI_API_KEY", "local-dev")
    model: str = os.getenv("OPENAI_MODEL", "claude")
    timeout_s: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "150"))
    max_steps: int = int(os.getenv("AGENT_MAX_STEPS", "8"))
    trace_dir: Path = ROOT / os.getenv("TRACE_DIR", "traces")


settings = Settings()
