"""Paths and runtime settings. Secrets come from .env only."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from . import faults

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
    # USD per million tokens, for the cost estimate in traces. None = not priced.
    price_in_per_mtok: float | None = None
    price_out_per_mtok: float | None = None
    # retries with backoff on model calls (transient errors only)
    max_retries: int = 2
    retry_base_s: float = 1.0
    # tool calls: per-attempt timeout and retries on transient errors
    tool_timeout_s: float = 10.0
    tool_retries: int = 2
    # fault injection for testing (see faults.py); empty in normal runs
    faults: tuple[tuple[str, str], ...] = ()
    # estimated tokens the model may see; older tool results are shortened above it (context.py)
    context_budget_tokens: int = 8000
    context_keep_recent: int = 2     # latest tool results always kept in full
    # LangGraph checkpoints (saved run state); None = in memory only, no resume
    checkpoint_db: str | None = None
    # per-run spend cap: estimated USD when priced, else total tokens. None = no cap
    run_max_cost_usd: float | None = None
    run_max_tokens: int | None = None
    # payment queue (the one write); None = payments off, as in evals
    payment_db: str | None = None


def _path(value: str) -> str | None:
    value = value.strip()
    if not value:
        return None
    p = Path(value)
    return str(p if p.is_absolute() else PROJECT_ROOT / p)


def _price(name: str) -> float | None:
    value = os.getenv(name, "").strip()
    return float(value) if value else None


def _opt(name: str, default: str, cast):
    value = os.getenv(name, default).strip()
    return cast(value) if value else None


def load_settings(**overrides: object) -> Settings:
    load_dotenv(PROJECT_ROOT / ".env")
    values: dict[str, object] = {
        "base_url": os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1"),
        "api_key": os.getenv("LLM_API_KEY", "local-dev"),
        "model": os.getenv("LLM_MODEL", "claude"),
        "max_steps": int(os.getenv("AGENT_MAX_STEPS", "12")),
        "timeout_s": float(os.getenv("LLM_TIMEOUT_S", "150")),
        "price_in_per_mtok": _price("LLM_PRICE_INPUT_PER_MTOK"),
        "price_out_per_mtok": _price("LLM_PRICE_OUTPUT_PER_MTOK"),
        "max_retries": int(os.getenv("LLM_MAX_RETRIES", "2")),
        "retry_base_s": float(os.getenv("LLM_RETRY_BASE_S", "1.0")),
        "tool_timeout_s": float(os.getenv("TOOL_TIMEOUT_S", "10")),
        "tool_retries": int(os.getenv("TOOL_MAX_RETRIES", "2")),
        "faults": faults.parse(os.getenv("INVOICE_AGENT_FAULTS")),
        "context_budget_tokens": int(os.getenv("CONTEXT_BUDGET_TOKENS", "8000")),
        "context_keep_recent": int(os.getenv("CONTEXT_KEEP_RECENT", "2")),
        "checkpoint_db": _path(os.getenv("CHECKPOINT_DB", "state/checkpoints.db")),
        "run_max_cost_usd": _opt("RUN_MAX_COST_USD", "0.25", float),
        "run_max_tokens": _opt("RUN_MAX_TOKENS", "120000", int),
        "payment_db": _path(os.getenv("PAYMENT_DB", "state/payments.db")),
    }
    values.update({k: v for k, v in overrides.items() if v is not None})
    return Settings(**values)  # type: ignore[arg-type]
