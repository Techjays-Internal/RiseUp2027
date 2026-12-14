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
    # Dev/eval only: a local SubAPI gateway (OpenAI-style, runs on a Claude subscription). See llm.py.
    subapi_base_url: str = "http://127.0.0.1:8787/v1"
    subapi_api_key: str = "local-dev"
    anthropic_api_key: str | None = None
    # Harness: every model call gets a time limit, and failed calls are retried
    # with exponential backoff (waits grow ~0.5s, 1s, 2s ... between attempts).
    llm_timeout_s: float = 60.0
    llm_max_retries: int = 3
    # Harness: context. Above this many input tokens, the Claude API clears old tool
    # results server-side (keeping the most recent ones), so long chats stay small.
    context_trigger_tokens: int = 30000
    context_keep_tool_uses: int = 4
    context_clear_at_least: int = 2000
    # Harness: budgets per run (one user message, including its confirmation steps).
    # When either is reached the agent stops cleanly with a short message instead of
    # calling the model again. A normal run uses 2-4 model calls and about $0.01-0.05.
    max_model_calls_per_run: int = 8
    max_cost_per_run_usd: float = 0.25  # clear only if it saves this much (each clear rewrites the cache)
    # Chat memory that survives an app restart (LangGraph checkpointer, SQLite file).
    checkpoint_db: str = str(ROOT_DIR / "data" / "checkpoints.db")

    default_due_days: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
