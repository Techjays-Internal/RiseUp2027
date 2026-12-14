"""Settings from environment (optionally a local .env file). Everything has a working default."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_key: str
    model: str
    max_steps: int
    app_dir: Path
    max_tokens: int = 150_000      # Week 2 harness: token budget per run (0 = off)
    retries: int = 3               # total tries for a transient model failure
    retry_base_s: float = 2.0      # backoff 2s, 4s, ...
    simulate_504: int = 0          # inject N fake 504s (demo/test the retry path)
    tool_timeout_s: float = 10.0   # per tool call (not apply_change: that waits for the developer)

    @property
    def log_path(self) -> Path:
        return self.app_dir / "decisions" / "decisions.jsonl"


def load_settings() -> Settings:
    load_dotenv(Path.cwd() / ".env", override=False)
    return Settings(
        base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
        api_key=os.getenv("OPENAI_API_KEY", "local-dev"),
        model=os.getenv("CRA_MODEL", "claude"),
        max_steps=int(os.getenv("CRA_MAX_STEPS", "12")),
        app_dir=Path(os.getenv("CRA_APP_DIR", str(PROJECT_ROOT / "demo_app"))),
        max_tokens=int(os.getenv("CRA_MAX_TOKENS", "150000")),
        retries=int(os.getenv("CRA_RETRIES", "3")),
        retry_base_s=float(os.getenv("CRA_RETRY_BASE_S", "2")),
        simulate_504=int(os.getenv("CRA_SIMULATE_504", "0")),
        tool_timeout_s=float(os.getenv("CRA_TOOL_TIMEOUT_S", "10")),
    )
