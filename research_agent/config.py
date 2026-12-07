"""Loads settings from the .env file so no key or limit is hard-coded."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()  # reads .env in the project root into environment variables


@dataclass(frozen=True)
class Settings:
    model: str = os.getenv("ANTHROPIC_MODEL", "claude-opus-5-5")
    max_steps: int = int(os.getenv("MAX_STEPS", "15"))
    max_pages: int = int(os.getenv("MAX_PAGES", "8"))
    min_domains: int = int(os.getenv("MIN_DOMAINS", "3"))  # distinct websites a report must cite
    # Estimated USD per run; 0 disables. Baseline: avg $0.11, most expensive passing run $0.32.
    max_cost_usd: float = float(os.getenv("MAX_COST_USD", "0.50"))
    # Context size (tokens) at which a run is wrapped up. Pages are capped at ~2k tokens each and
    # 8 per run, so normal runs stay far below this; it catches runaway runs.
    max_context_tokens: int = int(os.getenv("MAX_CONTEXT_TOKENS", "60000"))
    max_repeats: int = int(os.getenv("MAX_REPEATS", "3"))  # repeated identical tool calls before stopping
    api_max_retries: int = int(os.getenv("API_MAX_RETRIES", "4"))    # Claude API: retries on 429/5xx/network
    api_timeout_s: float = float(os.getenv("API_TIMEOUT_S", "120"))  # Claude API: max seconds per call


settings = Settings()
