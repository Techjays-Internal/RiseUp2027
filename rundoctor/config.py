"""Paths and settings. All LLM settings come from .env (never hard-coded)."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

RUNS_DIR = ROOT / "data" / "runs"      # the only data the agent's tools may read
LABELS_DIR = ROOT / "data" / "labels"  # hidden ground truth: evals only, never the agent
TRACES_DIR = ROOT / "traces"

# Agent limits and thresholds (explained in DECISIONS.md)
CONFIDENCE_OK = 0.80          # at or above this, stop and answer
MIN_CONFIDENCE = 0.50         # below this at the end, answer INSUFFICIENT_EVIDENCE
MAX_INVESTIGATE_STEPS = 4     # tool calls allowed in the log-only Investigate loop
MAX_RETRIEVE_ROUNDS = 2       # screenshot retrieval rounds
MAX_SCREENSHOTS_PER_ROUND = 2
LLM_TIMEOUT_S = 150


class ConfigError(Exception):
    pass


def llm_settings() -> dict:
    """Return base_url, api_key and model from .env, or raise a clear ConfigError."""
    keys = ["LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"]
    missing = [k for k in keys if not os.environ.get(k)]
    if missing:
        raise ConfigError(f"Missing {', '.join(missing)} in .env. Run: cp .env.example .env")
    return {
        "base_url": os.environ["LLM_BASE_URL"],
        "api_key": os.environ["LLM_API_KEY"],
        "model": os.environ["LLM_MODEL"],
    }
