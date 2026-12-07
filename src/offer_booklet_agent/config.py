"""Settings, paths and the LLM client. Everything secret comes from .env."""

import os
from pathlib import Path

import httpx
from dotenv import load_dotenv
from openai import AsyncOpenAI, OpenAI

ROOT = Path(__file__).resolve().parents[2]
MOCK_DATA = ROOT / "mock_data"
TRACES_DIR = ROOT / "traces"
OUTPUT_DIR = ROOT / "output"
TEMPLATES_DIR = Path(__file__).parent / "templates"

load_dotenv(ROOT / ".env")
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

BASE_URL = os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1")
API_KEY = os.getenv("OPENAI_API_KEY", "local-dev")
MODEL = os.getenv("OPENAI_MODEL", "claude")
MAX_STEPS = int(os.getenv("AGENT_MAX_STEPS", "15"))
# subAPI runs one CLI process per request; a single call can queue and then run for minutes.
REQUEST_TIMEOUT = float(os.getenv("OPENAI_TIMEOUT", "150"))
# Store websites: seconds per attempt, and retries after the first attempt (with exponential backoff).
FETCH_TIMEOUT = float(os.getenv("FETCH_TIMEOUT", "5"))
FETCH_RETRIES = int(os.getenv("FETCH_RETRIES", "2"))
# Per-run cost cap in USD at list prices (see PRICES_PER_MTOK). The run stops cleanly before it is exceeded.
MAX_COST_USD = float(os.getenv("AGENT_MAX_COST_USD", "0.25"))

# USD per 1M tokens (input, output) at Anthropic's list API prices. subAPI runs on a subscription, so this is
# what the run *would* cost on the API: an estimate for comparing runs, not a bill. subAPI's aliases follow the
# Claude Code CLI ("claude" = sonnet). Codex has no entry: set the two env vars below for any unlisted model.
PRICES_PER_MTOK = {
    "claude": (2.00, 10.00), "claude/sonnet": (2.00, 10.00), "claude-sonnet-5": (2.00, 10.00),
    "claude/haiku": (1.00, 5.00), "claude-haiku-4-5": (1.00, 5.00),
    "claude/opus": (5.00, 25.00), "claude-opus-5": (5.00, 25.00), "claude-opus-5-5": (4.00, 20.00),
}


def model_price(model: str = MODEL) -> tuple[float, float] | None:
    """(input, output) USD per 1M tokens, or None if the model has no known price."""
    if os.getenv("PRICE_INPUT_PER_MTOK") and os.getenv("PRICE_OUTPUT_PER_MTOK"):
        return float(os.environ["PRICE_INPUT_PER_MTOK"]), float(os.environ["PRICE_OUTPUT_PER_MTOK"])
    return PRICES_PER_MTOK.get(model)


def cost_usd(prompt_tokens: int | None, completion_tokens: int | None, model: str = MODEL) -> float | None:
    price = model_price(model)
    if price is None or prompt_tokens is None or completion_tokens is None:
        return None
    return round((prompt_tokens * price[0] + completion_tokens * price[1]) / 1_000_000, 6)


def make_client() -> OpenAI:
    # max_retries=0: subAPI asks clients not to retry in a tight loop (it wastes allowance).
    return OpenAI(base_url=BASE_URL, api_key=API_KEY, max_retries=0, timeout=REQUEST_TIMEOUT)


def make_async_client() -> AsyncOpenAI:
    return AsyncOpenAI(base_url=BASE_URL, api_key=API_KEY, max_retries=0, timeout=REQUEST_TIMEOUT)


def check_llm_endpoint() -> None:
    """Fail fast with a useful message if subAPI (or the configured endpoint) is not reachable."""
    try:
        httpx.get(f"{BASE_URL.rstrip('/')}/models", headers={"Authorization": f"Bearer {API_KEY}"}, timeout=5)
    except httpx.HTTPError as exc:
        raise SystemExit(
            f"Cannot reach the LLM endpoint at {BASE_URL} ({exc.__class__.__name__}).\n"
            "Start subAPI first: cd <subAPI folder> && npm start   (see docs/SETUP.md)"
        ) from None
