"""Runtime configuration. All secrets come from .env (never from code)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
TRACE_DIR = ROOT / "traces"
SKILLS_DIR = Path(__file__).resolve().parent / "skills"

# Where model calls go (qualifier/llm.py, DECISIONS.md D19). "subapi": a local subAPI gateway that uses the
# signed-in Claude Code CLI, no API key. "anthropic": the Anthropic API with ANTHROPIC_API_KEY.
LLM_BACKEND = os.getenv("LLM_BACKEND", "subapi").strip().lower()
SUBAPI_BASE_URL = os.getenv("SUBAPI_BASE_URL", "http://127.0.0.1:8787/v1")
SUBAPI_API_KEY = os.getenv("SUBAPI_API_KEY", "local-dev")  # the gateway's own key, only if it has one set
SUBAPI_TIMEOUT_S = float(os.getenv("SUBAPI_TIMEOUT_S", "450"))  # up to 5 min in the gateway queue + 2 min to run
SUBAPI_RETRIES = int(os.getenv("SUBAPI_RETRIES", "2"))  # same for every build; subAPI's tool calling is emulated and flaky

# Bare Anthropic model ids. Override in .env.
MODEL = os.getenv("MODEL", "claude-sonnet-5-5")
WEAK_MODEL = os.getenv("WEAK_MODEL", "claude-haiku-4-5")  # used to deliberately weaken the agent in evals
MAX_STEPS = int(os.getenv("MAX_STEPS", "15"))
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "2048"))

# USD per million tokens (input, output). Used only to estimate cost in traces.
# VERIFY against https://www.anthropic.com/pricing before quoting numbers; unknown models cost 0.
PRICING_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-haiku-4-5": (1.0, 5.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-opus-4-5": (5.0, 25.0),
    "claude-sonnet-5-5": (3.0, 15.0),  # VERIFY
    "claude-haiku-5-5": (1.0, 5.0),  # VERIFY
    "claude-opus-5-5": (5.0, 25.0),  # VERIFY
}


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    key = model.split(":")[-1]
    key = next((k for k in PRICING_PER_MTOK if key.startswith(k)), key)
    pin, pout = PRICING_PER_MTOK.get(key, (0.0, 0.0))
    return round((input_tokens * pin + output_tokens * pout) / 1_000_000, 6)
