"""Settings loaded from .env (keys never live in code)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

CASES_DIR = ROOT / "cases"
POLICY_PATH = ROOT / "policy" / "lumbar_mri.yaml"
TRACES_DIR = ROOT / "traces"
EVALS_DIR = ROOT / "evals"
SPLITS_PATH = EVALS_DIR / "splits.json"
# Overridable so tests never open the real file (SQLite must not be shared between the host and a
# Docker container: doing so corrupted it twice on Dec 4).
CHECKPOINT_DB = Path(os.getenv("PRIORAUTH_CHECKPOINT_DB") or ROOT / ".checkpoints" / "checkpoints.sqlite")


# USD per 1M tokens: (input, cached input, output). gpt-4.1 checked on 2026-12-10 against
# https://developers.openai.com/api/docs/models/gpt-4.1 . For any other model set PRICE_*_PER_MTOK in .env;
# with no price known, cost is logged as null (unknown), never as 0.
DEFAULT_PRICES: dict[str, tuple[float, float, float]] = {
    "gpt-4.1": (2.00, 0.50, 8.00),
    "gpt-4.1-mini": (0.40, 0.10, 1.60),
    "gpt-4o-mini": (0.15, 0.075, 0.60),   # Week 3: the deliberately weaker model (evals must catch it)
}


def _env_float(name: str) -> float | None:
    raw = (os.getenv(name) or "").strip()
    return float(raw) if raw else None


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str | None
    model: str
    max_steps: int
    price_in: float | None = None      # USD per 1M input tokens
    price_cached: float | None = None  # USD per 1M cached input tokens
    price_out: float | None = None     # USD per 1M output tokens
    max_cost_usd: float | None = 0.25  # per-run cost cap; None = no cap

    def cost_usd(self, tokens_in: int, tokens_out: int, cached: int = 0) -> float | None:
        if self.price_in is None or self.price_out is None:
            return None
        cached = min(cached or 0, tokens_in)
        p_cached = self.price_cached if self.price_cached is not None else self.price_in
        usd = ((tokens_in - cached) * self.price_in + cached * p_cached + tokens_out * self.price_out) / 1e6
        return round(usd, 6)

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.model)

    @property
    def endpoint_host(self) -> str:
        return urlparse(self.base_url).netloc if self.base_url else "api.openai.com"


def get_settings() -> Settings:
    model = (os.getenv("MODEL_NAME") or "").strip()
    d_in, d_cached, d_out = DEFAULT_PRICES.get(model, (None, None, None))
    p_in, p_cached, p_out = (_env_float("PRICE_IN_PER_MTOK"), _env_float("PRICE_CACHED_PER_MTOK"),
                             _env_float("PRICE_OUT_PER_MTOK"))
    return Settings(
        api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        base_url=(os.getenv("OPENAI_BASE_URL") or "").strip() or None,
        model=model,
        max_steps=int(os.getenv("MAX_STEPS", "10")),
        price_in=p_in if p_in is not None else d_in,
        price_cached=p_cached if p_cached is not None else d_cached,
        price_out=p_out if p_out is not None else d_out,
        max_cost_usd=_cost_cap(),
    )


def disabled_tools() -> set[str]:
    """Tools switched off for this process (PRIORAUTH_DISABLED_TOOLS=count_weeks,read_note). Only used to weaken
    the agent on purpose, to check that the evals notice (Week 3)."""
    return {t.strip() for t in (os.getenv("PRIORAUTH_DISABLED_TOOLS") or "").split(",") if t.strip()}


def judge_model() -> str:
    return (os.getenv("JUDGE_MODEL") or "gpt-4.1").strip()


def _cost_cap() -> float | None:
    raw = (os.getenv("MAX_COST_USD") or "").strip().lower()
    if raw in ("none", "off", "0"):
        return None
    return float(raw) if raw else 0.25
