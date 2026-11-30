"""Central configuration. Values come from environment variables / .env so the
LLM provider can be swapped without code changes (needed for Week 3 evals)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    database_url: str = f"sqlite:///{(ROOT_DIR / 'data' / 'training.db').as_posix()}"

    # LLM provider: "anthropic" (main, default) or "ollama" (local offline backup)
    llm_provider: str = "anthropic"
    llm_model: str = "claude-opus-5-5"
    llm_effort: str = "medium"  # Claude effort: low | medium | high
    ollama_base_url: str = "http://localhost:11434"
    anthropic_api_key: str | None = None

    default_due_days: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
