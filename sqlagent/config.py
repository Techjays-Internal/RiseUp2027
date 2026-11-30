"""Settings read from the environment (.env in the project root)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")


@dataclass(frozen=True)
class Settings:
    llm_base_url: str = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1")
    llm_api_key: str = os.getenv("LLM_API_KEY", "local-dev")
    llm_model: str = os.getenv("LLM_MODEL", "claude")
    database_url: str = os.environ.get("DATABASE_URL", "")
    max_steps: int = int(os.getenv("AGENT_MAX_STEPS", "8"))
    # Rows shown to the model per query; the full result (up to max_result_rows) goes to the caller.
    rows_for_model: int = int(os.getenv("AGENT_ROWS_FOR_MODEL", "30"))
    max_result_rows: int = int(os.getenv("AGENT_MAX_RESULT_ROWS", "500"))
    trace_dir: Path = ROOT / "traces"


settings = Settings()
