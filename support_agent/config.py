"""Settings loaded from .env (never from code)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", override=False)


def _env(name: str, default: str) -> str:
    value = os.getenv(name, default)
    # Allow inline comments in .env values ("claude   # comment").
    return value.split("#", 1)[0].strip() or default


@dataclass(frozen=True)
class Settings:
    llm_base_url: str
    llm_api_key: str
    agent_model: str
    max_steps: int
    llm_timeout_s: float
    store_today: date
    db_path: Path
    trace_dir: Path
    checkpoint_db: Path | None  # None: conversations kept in memory only
    price_input_per_mtok: float
    price_output_per_mtok: float
    confirm_in_code: bool = True  # P3: writes run only after the customer confirms, enforced by the tools
    agent_mode: str = "case"      # "case" (fixed prompt, 4 tools; docs/case-file-mode.md) or "skills" (load on demand)


AGENT_MODES = ("skills", "case")


def _agent_mode() -> str:
    mode = _env("AGENT_MODE", "case").lower()
    if mode not in AGENT_MODES:
        raise ValueError(f"AGENT_MODE must be one of {', '.join(AGENT_MODES)}; got '{mode}'")
    return mode


def get_settings() -> Settings:
    return Settings(
        llm_base_url=_env("LLM_BASE_URL", "http://127.0.0.1:8787/v1").rstrip("/"),
        llm_api_key=_env("LLM_API_KEY", "local-dev"),
        agent_model=_env("AGENT_MODEL", "claude"),
        max_steps=int(_env("MAX_STEPS", "12")),
        llm_timeout_s=float(_env("LLM_TIMEOUT_S", "180")),
        store_today=date.fromisoformat(_env("STORE_TODAY", "2026-12-01")),
        db_path=ROOT / _env("DB_PATH", "data/store.db"),
        trace_dir=ROOT / _env("TRACE_DIR", "traces"),
        checkpoint_db=None if _env("CHECKPOINT_DB", "data/checkpoints.db") == "memory"
        else ROOT / _env("CHECKPOINT_DB", "data/checkpoints.db"),
        confirm_in_code=_env("CONFIRM_IN_CODE", "true").lower() in ("1", "true", "yes"),
        agent_mode=_agent_mode(),
        price_input_per_mtok=float(_env("PRICE_INPUT_PER_MTOK", "3.0")),
        price_output_per_mtok=float(_env("PRICE_OUTPUT_PER_MTOK", "15.0")),
    )
