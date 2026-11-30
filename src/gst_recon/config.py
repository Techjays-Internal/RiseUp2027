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
