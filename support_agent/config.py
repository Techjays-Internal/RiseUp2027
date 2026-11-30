"""Settings with working defaults, so a fresh clone runs without a .env file."""

import os
import sys
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

try:  # optional: .env overrides
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:
    pass


@dataclass(frozen=True)
class Settings:
    base_url: str = os.getenv("SUPPORT_AGENT_BASE_URL", "http://127.0.0.1:8787/v1")
    api_key: str = os.getenv("SUPPORT_AGENT_API_KEY", "local-dev")
    model: str = os.getenv("SUPPORT_AGENT_MODEL", "claude-opus-5-5")
    effort: str = os.getenv("SUPPORT_AGENT_EFFORT", "low")
    # Policy checks use a fixed store date so evals are repeatable.
    store_date: date = date(2026, 12, 4)


settings = Settings()


def require_gateway() -> None:
    """Fail fast with a clear message if the SubAPI gateway is not running."""
    health = settings.base_url.rsplit("/v1", 1)[0] + "/health"
    try:
        urllib.request.urlopen(health, timeout=3).read()
    except Exception as e:  # noqa: BLE001
        sys.exit(
            f"Model gateway not reachable at {health} ({e}).\n"
            "Start SubAPI first: git clone https://github.com/arjun-techjays/subAPI && cd subAPI && "
            "claude auth login && npm start\n"
            "Or point SUPPORT_AGENT_BASE_URL at another OpenAI-compatible endpoint."
        )
