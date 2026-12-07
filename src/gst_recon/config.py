"""Settings read from .env. The only place configuration enters the program.

Defaults point at the local subAPI gateway, so a fresh clone runs on the
developer's Claude Code subscription. Production changes .env, never code.
"""

import os
from decimal import Decimal

import httpx
from dotenv import load_dotenv

load_dotenv()

LLM_MODEL = os.getenv("LLM_MODEL", "openai:claude")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "local-dev")
MATCH_TOLERANCE = Decimal(os.getenv("MATCH_TOLERANCE", "0.00"))
MAX_STEPS = int(os.getenv("MAX_STEPS", "8"))  # hard cap on model calls per run
MAX_COST_USD = float(os.getenv("MAX_COST_USD", "0.20"))  # per-run cost cap; the run stops cleanly when reached
LOOP_LIMIT = int(os.getenv("LOOP_LIMIT", "2"))  # identical tool calls allowed per run before it stops
TOOL_TIMEOUT_S = float(os.getenv("TOOL_TIMEOUT_S", "10"))
TOOL_RETRIES = int(os.getenv("TOOL_RETRIES", "1"))  # extra attempts after a timeout or I/O error
SUMMARY_TOP_N = int(os.getenv("SUMMARY_TOP_N", "10"))  # issues per page in reconciliation_summary
REPORTS_DIR = os.getenv("REPORTS_DIR", "out/reports")  # month-end reports, one folder per period
OUTBOX_DIR = os.getenv("OUTBOX_DIR", "out/outbox")  # report packages awaiting human approval

# USD per million tokens (input, output), Anthropic list prices as of 2026-11-03. Matched by substring of the
# model name, first hit wins; "claude" alone is subAPI's default (Sonnet). Unknown models get the Opus price so
# the cost cap errs on the safe side. LLM_PRICE_PER_MTOK="in,out" in .env overrides the table.
PRICES_PER_MTOK = {"haiku": (0.10, 0.50), "opus": (4.00, 20.00), "sonnet": (2.00, 10.00), "claude": (2.00, 10.00)}


def require_llm_endpoint() -> None:
    """Fail fast with a clear message if the LLM endpoint cannot be reached at all.

    Any HTTP answer (even 401/404) means the server is there; only a connection
    failure stops the run, so this works for subAPI and real providers alike.
    """
    try:
        httpx.get(LLM_BASE_URL.rstrip("/") + "/models", timeout=5)
    except httpx.HTTPError as e:
        raise SystemExit(
            f"Cannot reach the LLM endpoint at {LLM_BASE_URL} ({type(e).__name__}).\n"
            "If you use subAPI, start it in another terminal with `npm start` and check "
            "`curl http://127.0.0.1:8787/health`. Otherwise check LLM_BASE_URL in .env."
        ) from None


def model_for(role: str | None = None) -> str:
    """Per-role override (e.g. LLM_MODEL_CRITIC), falling back to LLM_MODEL."""
    return (role and os.getenv(f"LLM_MODEL_{role.upper()}")) or LLM_MODEL


def price_for(model: str) -> tuple[float, float]:
    """(input, output) USD per million tokens for a "provider:model" name."""
    if override := os.getenv("LLM_PRICE_PER_MTOK"):
        price_in, price_out = (float(x) for x in override.split(","))
        return price_in, price_out
    name = model.split(":", 1)[-1].lower()
    return next((p for key, p in PRICES_PER_MTOK.items() if key in name), PRICES_PER_MTOK["opus"])


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = price_for(model)
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000
