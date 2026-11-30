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
