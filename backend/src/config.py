"""Application configuration loaded from environment variables / .env.

All URLs, keys, model names and limits live here. Application logic receives a
Settings object instead of reading the environment directly.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Repository root: backend/src/config.py -> parents[2]
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Development defaults. Override any of them in .env.
_DEFAULTS = {
    "OPENAI_BASE_URL": "http://127.0.0.1:8787/v1",
    "OPENAI_API_KEY": "local-dev",
    "OPENAI_MODEL": "claude",
    "LLM_TIMEOUT_SECONDS": "120",
    "LLM_MAX_RETRIES": "0",
    "AGENT_MAX_ITERATIONS": "5",
    "MFAPI_BASE_URL": "https://api.mfapi.in",
    "MFAPI_TIMEOUT_SECONDS": "10",
    "TRACE_DIR": "traces",
    # Thursday: LangGraph agent and stock data
    "GRAPH_AGENT_MAX_MODEL_CALLS": "8",
    "ALPHA_VANTAGE_API_KEY": "",
    "ALPHA_VANTAGE_BASE_URL": "https://www.alphavantage.co",
    "ALPHA_VANTAGE_TIMEOUT_SECONDS": "15",
    # Friday: retry transient MFapi.in failures (timeouts, connection errors, HTTP 5xx)
    "MFAPI_MAX_RETRIES": "1",
    "MFAPI_RETRY_BACKOFF_SECONDS": "1",
}


@dataclass(frozen=True)
class Settings:
    openai_base_url: str
    openai_api_key: str = field(repr=False)
    openai_model: str
    llm_timeout_seconds: float
    llm_max_retries: int
    agent_max_iterations: int
    mfapi_base_url: str
    mfapi_timeout_seconds: float
    trace_dir: Path
    # Defaults keep older Settings(...) constructions (e.g. Tuesday's tests) working.
    graph_agent_max_model_calls: int = 8
    alpha_vantage_api_key: str = field(default="", repr=False)  # never printed or logged
    alpha_vantage_base_url: str = "https://www.alphavantage.co"
    alpha_vantage_timeout_seconds: float = 15
    mfapi_max_retries: int = 1
    mfapi_retry_backoff_seconds: float = 1.0


def _get(name: str) -> str:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return _DEFAULTS[name]
    return value.strip()


def load_settings(env_file: Path | None = None) -> Settings:
    """Load settings from .env (if present) and the process environment."""
    load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)

    trace_dir = Path(_get("TRACE_DIR"))
    if not trace_dir.is_absolute():
        trace_dir = PROJECT_ROOT / trace_dir

    return Settings(
        openai_base_url=_get("OPENAI_BASE_URL"),
        openai_api_key=_get("OPENAI_API_KEY"),
        openai_model=_get("OPENAI_MODEL"),
        llm_timeout_seconds=float(_get("LLM_TIMEOUT_SECONDS")),
        llm_max_retries=int(_get("LLM_MAX_RETRIES")),
        agent_max_iterations=int(_get("AGENT_MAX_ITERATIONS")),
        mfapi_base_url=_get("MFAPI_BASE_URL").rstrip("/"),
        mfapi_timeout_seconds=float(_get("MFAPI_TIMEOUT_SECONDS")),
        trace_dir=trace_dir,
        graph_agent_max_model_calls=int(_get("GRAPH_AGENT_MAX_MODEL_CALLS")),
        alpha_vantage_api_key=_get("ALPHA_VANTAGE_API_KEY"),
        alpha_vantage_base_url=_get("ALPHA_VANTAGE_BASE_URL").rstrip("/"),
        alpha_vantage_timeout_seconds=float(_get("ALPHA_VANTAGE_TIMEOUT_SECONDS")),
        mfapi_max_retries=max(0, int(_get("MFAPI_MAX_RETRIES"))),
        mfapi_retry_backoff_seconds=max(0.0, float(_get("MFAPI_RETRY_BACKOFF_SECONDS"))),
    )
