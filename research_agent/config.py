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


settings = Settings()
