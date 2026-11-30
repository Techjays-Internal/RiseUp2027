"""Settings from .env (never hard-code keys)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
CASES_DIR = ROOT / "data" / "cases"
RUNS_DIR = ROOT / "runs"
RESULTS_DIR = ROOT / "evals" / "results"

load_dotenv(ROOT / ".env")


@dataclass
class Settings:
    base_url: str = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1")
    api_key: str = os.getenv("LLM_API_KEY", "local-dev")
    model: str = os.getenv("AGENT_MODEL", "claude")
    max_steps: int = int(os.getenv("AGENT_MAX_STEPS", "16"))
    timeout_s: float = float(os.getenv("LLM_TIMEOUT_S", "180"))
