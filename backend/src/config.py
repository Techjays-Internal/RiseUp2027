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
    # Week 2 Day 2: timeouts and the shared retry policy (services/retry.py)
    "LLM_CONNECT_TIMEOUT_SECONDS": "10",
    "ALPHA_VANTAGE_MAX_RETRIES": "0",
    "ALPHA_VANTAGE_RETRY_BACKOFF_SECONDS": "2",
    "RETRY_MAX_BACKOFF_SECONDS": "8",
    "RETRY_AFTER_MAX_SECONDS": "10",
    "RETRY_BUDGET_SECONDS": "30",
    "RETRY_JITTER": "true",
    # Week 2 Day 3: execution control (agent/run_control.py)
    "AGENT_RUN_TIMEOUT_SECONDS": "180",
    "MAX_TOOL_CALLS_PER_TURN": "6",
    "MAX_TOOL_CALLS_PER_RUN": "15",
    "MAX_STOCK_CALLS_PER_RUN": "3",
    # Week 2 Day 4: context budget, logging, optional pricing (no price is assumed by default)
    "MAX_CONTEXT_TOKENS": "24000",
    "CONTEXT_CHARS_PER_TOKEN": "1.5",
    "LOG_FORMAT": "text",
    "MODEL_PRICING_MODEL": "",
    "MODEL_PRICE_INPUT_PER_MTOK": "",
    "MODEL_PRICE_OUTPUT_PER_MTOK": "",
    "MODEL_PRICE_CURRENCY": "USD",
    "MODEL_PRICING_SOURCE": "",
    # Week 2 Day 5: what to do with a *confirmed* NAV/price mismatch (agent/grounding.py)
    "GROUNDING_POLICY": "block_confirmed",
    # Week 2 completion: loop detection and per-run token / cost budgets
    "MAX_IDENTICAL_TOOL_CALLS": "2",
    "MAX_RUN_TOKENS": "100000",
    "MAX_RUN_COST": "",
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
    # Week 2 Day 2: timeouts and retry policy
    llm_connect_timeout_seconds: float = 10.0
    alpha_vantage_max_retries: int = 0          # 0: protect the ~25 requests/day free quota
    alpha_vantage_retry_backoff_seconds: float = 2.0
    retry_max_backoff_seconds: float = 8.0      # cap for one exponential backoff delay
    retry_after_max_seconds: float = 10.0       # longest Retry-After we are willing to wait
    retry_budget_seconds: float = 30.0          # max time for all attempts of one provider request
    retry_jitter: bool = True
    # Week 2 Day 3: execution control
    agent_run_timeout_seconds: float = 180.0    # whole LangGraph run: model calls + tools
    max_tool_calls_per_turn: int = 6            # 4 parallel searches + headroom
    max_tool_calls_per_run: int = 15            # golden max is 5; 4 renamed funds + compare needs ~9
    max_stock_calls_per_run: int = 3            # Alpha Vantage free tier: ~25 requests/day
    # Week 2 Day 4: context budget (estimated tokens; see agent/context_manager.py) and logging
    max_context_tokens: int = 24000
    context_chars_per_token: float = 1.5        # conservative: measured ~1.5-2.5 chars/token on tool JSON
    log_format: str = "text"                    # text | json
    # Optional model pricing. Cost is reported only when all of these are set and the pricing
    # model matches the model id; nothing is assumed from the model name.
    model_pricing_model: str = ""
    model_price_input_per_mtok: float | None = None
    model_price_output_per_mtok: float | None = None
    model_price_currency: str = "USD"
    model_pricing_source: str = ""
    # Week 2 Day 5: block_confirmed = withhold an answer with a confirmed NAV/price mismatch;
    # warn = never block (every other grounding result is warn-only in both modes)
    grounding_policy: str = "block_confirmed"
    # Week 2 completion: loop detection and per-run budgets
    max_identical_tool_calls: int = 2     # same tool + same validated args; the 2nd is a cache hit
    max_run_tokens: int = 100000          # reported input+output tokens per run (golden max ~23k)
    max_run_cost: float | None = None     # only enforced when model pricing is configured


def _get(name: str) -> str:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return _DEFAULTS[name]
    return value.strip()


def _positive(name: str) -> float:
    value = float(_get(name))
    if value <= 0:
        raise ValueError(f"{name} must be greater than 0.")  # the name only, never the value
    return value


def _positive_int(name: str) -> int:
    value = int(_get(name))
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return value


def _flag(name: str) -> bool:
    return _get(name).lower() in {"1", "true", "yes", "on"}


def _optional_price(name: str) -> float | None:
    raw = _get(name)
    if raw == "":
        return None
    value = float(raw)
    if value < 0:
        raise ValueError(f"{name} must not be negative.")
    return value


def _log_format() -> str:
    value = _get("LOG_FORMAT").lower()
    if value not in {"text", "json"}:
        raise ValueError("LOG_FORMAT must be 'text' or 'json'.")
    return value


def _grounding_policy() -> str:
    value = _get("GROUNDING_POLICY").lower()
    if value not in {"warn", "block_confirmed"}:
        raise ValueError("GROUNDING_POLICY must be 'warn' or 'block_confirmed'.")
    return value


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
        llm_timeout_seconds=_positive("LLM_TIMEOUT_SECONDS"),
        llm_max_retries=int(_get("LLM_MAX_RETRIES")),
        agent_max_iterations=int(_get("AGENT_MAX_ITERATIONS")),
        mfapi_base_url=_get("MFAPI_BASE_URL").rstrip("/"),
        mfapi_timeout_seconds=_positive("MFAPI_TIMEOUT_SECONDS"),
        trace_dir=trace_dir,
        graph_agent_max_model_calls=int(_get("GRAPH_AGENT_MAX_MODEL_CALLS")),
        alpha_vantage_api_key=_get("ALPHA_VANTAGE_API_KEY"),
        alpha_vantage_base_url=_get("ALPHA_VANTAGE_BASE_URL").rstrip("/"),
        alpha_vantage_timeout_seconds=_positive("ALPHA_VANTAGE_TIMEOUT_SECONDS"),
        mfapi_max_retries=max(0, int(_get("MFAPI_MAX_RETRIES"))),
        mfapi_retry_backoff_seconds=max(0.0, float(_get("MFAPI_RETRY_BACKOFF_SECONDS"))),
        llm_connect_timeout_seconds=_positive("LLM_CONNECT_TIMEOUT_SECONDS"),
        alpha_vantage_max_retries=max(0, int(_get("ALPHA_VANTAGE_MAX_RETRIES"))),
        alpha_vantage_retry_backoff_seconds=max(0.0, float(_get("ALPHA_VANTAGE_RETRY_BACKOFF_SECONDS"))),
        retry_max_backoff_seconds=max(0.0, float(_get("RETRY_MAX_BACKOFF_SECONDS"))),
        retry_after_max_seconds=max(0.0, float(_get("RETRY_AFTER_MAX_SECONDS"))),
        retry_budget_seconds=_positive("RETRY_BUDGET_SECONDS"),
        retry_jitter=_flag("RETRY_JITTER"),
        agent_run_timeout_seconds=_positive("AGENT_RUN_TIMEOUT_SECONDS"),
        max_tool_calls_per_turn=_positive_int("MAX_TOOL_CALLS_PER_TURN"),
        max_tool_calls_per_run=_positive_int("MAX_TOOL_CALLS_PER_RUN"),
        max_stock_calls_per_run=_positive_int("MAX_STOCK_CALLS_PER_RUN"),
        max_context_tokens=_positive_int("MAX_CONTEXT_TOKENS"),
        context_chars_per_token=_positive("CONTEXT_CHARS_PER_TOKEN"),
        log_format=_log_format(),
        model_pricing_model=_get("MODEL_PRICING_MODEL"),
        model_price_input_per_mtok=_optional_price("MODEL_PRICE_INPUT_PER_MTOK"),
        model_price_output_per_mtok=_optional_price("MODEL_PRICE_OUTPUT_PER_MTOK"),
        model_price_currency=_get("MODEL_PRICE_CURRENCY").upper(),
        model_pricing_source=_get("MODEL_PRICING_SOURCE"),
        grounding_policy=_grounding_policy(),
        max_identical_tool_calls=_positive_int("MAX_IDENTICAL_TOOL_CALLS"),
        max_run_tokens=_positive_int("MAX_RUN_TOKENS"),
        max_run_cost=_optional_price("MAX_RUN_COST"),
    )
