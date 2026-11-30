"""Paths and runtime settings. Secrets come from .env only."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "ap.db"
INVOICE_DIR = DATA_DIR / "invoices"
EVALS_DIR = PROJECT_ROOT / "evals"
TRACE_DIR = PROJECT_ROOT / "traces"


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_key: str
    model: str
    max_steps: int
    timeout_s: float


def load_settings(**overrides: object) -> Settings:
    load_dotenv(PROJECT_ROOT / ".env")
    values: dict[str, object] = {
        "base_url": os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1"),
        "api_key": os.getenv("LLM_API_KEY", "local-dev"),
        "model": os.getenv("LLM_MODEL", "claude"),
        "max_steps": int(os.getenv("AGENT_MAX_STEPS", "12")),
        "timeout_s": float(os.getenv("LLM_TIMEOUT_S", "150")),
    }
    values.update({k: v for k, v in overrides.items() if v is not None})
    return Settings(**values)  # type: ignore[arg-type]
