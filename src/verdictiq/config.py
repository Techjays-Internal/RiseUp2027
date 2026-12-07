"""Settings loaded from environment (.env is read if present). Never print the API key."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(REPO_ROOT / ".env")


def runs_dir() -> Path:
    """Trace + checkpoint folder. VERDICTIQ_RUNS_DIR overrides it; read at call time so tests can monkeypatch."""
    return Path(os.getenv("VERDICTIQ_RUNS_DIR") or REPO_ROOT / "runs")


def holds_dir() -> Path:
    """Hold-register folder. VERDICTIQ_HOLDS_DIR overrides it; read at call time."""
    return Path(os.getenv("VERDICTIQ_HOLDS_DIR") or REPO_ROOT / "holds")


RUNS_DIR = runs_dir()    # import-time defaults (kept for existing callers)
HOLDS_DIR = holds_dir()


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_key: str
    model: str
    llm_mode: str  # "subapi" | "mock"
    cost_in_per_mtok: float
    cost_out_per_mtok: float
    timeout_s: float = 150.0          # VERDICTIQ_LLM_TIMEOUT_S
    max_retries: int = 3              # VERDICTIQ_LLM_MAX_RETRIES: total attempts per LLM call
    max_llm_calls: int = 12           # VERDICTIQ_MAX_LLM_CALLS: per-run LLM call budget
    max_steps: int = 4                # VERDICTIQ_MAX_STEPS: tool steps per investigation
    max_run_steps: int = 12           # VERDICTIQ_MAX_RUN_STEPS: tool steps per run
    max_cost_usd: float = 0.10        # VERDICTIQ_MAX_COST_USD: estimated $ per run
    max_run_seconds: float = 300.0    # VERDICTIQ_MAX_RUN_SECONDS: wall time per run
    faults: str = ""                  # VERDICTIQ_FAULTS: fault injection spec (tests / manual checks only)


def _env_float(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, "") or default)
    except ValueError:
        return default
    return value if value > 0 else default


def _env_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, "") or default)
    except ValueError:
        return default
    return value if value > 0 else default


def get_settings(llm_mode: str | None = None) -> Settings:
    return Settings(
        base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
        api_key=os.getenv("OPENAI_API_KEY", "local-dev"),
        model=os.getenv("OPENAI_MODEL", "claude"),
        llm_mode=(llm_mode or os.getenv("VERDICTIQ_LLM", "subapi")).lower(),
        cost_in_per_mtok=float(os.getenv("VERDICTIQ_COST_INPUT_PER_MTOK", "3.0")),
        cost_out_per_mtok=float(os.getenv("VERDICTIQ_COST_OUTPUT_PER_MTOK", "15.0")),
        timeout_s=_env_float("VERDICTIQ_LLM_TIMEOUT_S", 150.0),
        max_retries=_env_int("VERDICTIQ_LLM_MAX_RETRIES", 3),
        max_llm_calls=_env_int("VERDICTIQ_MAX_LLM_CALLS", 12),
        max_steps=_env_int("VERDICTIQ_MAX_STEPS", 4),
        max_run_steps=_env_int("VERDICTIQ_MAX_RUN_STEPS", 12),
        max_cost_usd=_env_float("VERDICTIQ_MAX_COST_USD", 0.10),
        max_run_seconds=_env_float("VERDICTIQ_MAX_RUN_SECONDS", 300.0),
        faults=os.getenv("VERDICTIQ_FAULTS", ""),
    )
