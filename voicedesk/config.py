"""Settings, read once from the environment (.env). Secrets live only in .env; see .env.example."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _str(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def _int(name: str, default: int) -> int:
    return int(_str(name, str(default)))


def _float(name: str, default: float) -> float:
    return float(_str(name, str(default)))


@dataclass(frozen=True)
class Settings:
    provider: str                 # "gemini" or "openai"
    gemini_api_key: str | None
    gemini_model: str
    gemini_api_version: str
    gemini_voice: str | None
    tts_model: str                # renders the pre-recorded greeting
    openai_api_key: str | None
    openai_model: str
    domain: str
    max_tool_calls: int           # per call
    max_tokens: int               # per call, input + output
    max_cost_usd: float           # per call, estimated from the prices below
    max_call_seconds: int
    tool_timeout_s: float
    turn_timeout_s: float
    turn_nudge_s: float           # re-send a caller turn once if the model shows no sign of life by then
    price_in_per_m: float         # USD per 1M input tokens, for cost estimates
    price_out_per_m: float        # USD per 1M output tokens
    voice_host: str
    voice_port: int
    trace_dir: Path
    eval_concurrency: int
    # Retries for transient tool failures (reads only), with capped exponential backoff.
    tool_retries: int = 2
    tool_backoff_s: float = 0.2
    tool_backoff_max_s: float = 1.0
    # Fault injection for evals only: tools hidden from the model, and tools made to fail
    # ("down" always fails, "flaky" fails once then works, "slow" times out, "empty" returns nothing).
    disabled_tools: tuple = ()
    tool_faults: dict = field(default_factory=dict)

    @property
    def model(self) -> str:
        return self.gemini_model if self.provider == "gemini" else self.openai_model

    def require_key(self) -> str:
        key = self.gemini_api_key if self.provider == "gemini" else self.openai_api_key
        if not key:
            env = "GEMINI_API_KEY" if self.provider == "gemini" else "OPENAI_API_KEY"
            raise SystemExit(f"{env} is not set. Copy .env.example to .env and fill it in.")
        return key


def load_settings() -> Settings:
    provider = (_str("LLM_PROVIDER", "gemini") or "gemini").lower()
    if provider not in {"gemini", "openai"}:
        raise SystemExit(f"LLM_PROVIDER must be 'gemini' or 'openai', not {provider!r}")
    return Settings(
        provider=provider,
        gemini_api_key=_str("GEMINI_API_KEY"),
        gemini_model=_str("GEMINI_LIVE_MODEL", "gemini-3.8-live"),
        gemini_api_version=_str("GEMINI_API_VERSION", "v1beta"),
        gemini_voice=_str("GEMINI_VOICE"),
        tts_model=_str("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts"),
        openai_api_key=_str("OPENAI_API_KEY"),
        openai_model=_str("OPENAI_REALTIME_MODEL", "gpt-realtime"),
        domain=_str("DOMAIN", "electricity"),
        max_tool_calls=_int("MAX_TOOL_CALLS_PER_CALL", 15),
        max_tokens=_int("MAX_TOKENS_PER_CALL", 1000000),
        max_cost_usd=_float("MAX_COST_PER_CALL_USD", 0.50),
        max_call_seconds=_int("MAX_CALL_SECONDS", 600),
        tool_timeout_s=_float("TOOL_TIMEOUT_SECONDS", 5.0),
        turn_timeout_s=_float("TURN_TIMEOUT_SECONDS", 45.0),
        turn_nudge_s=_float("TURN_NUDGE_SECONDS", 10.0),
        price_in_per_m=_float("PRICE_INPUT_PER_M_TOKENS_USD", 0.75),
        price_out_per_m=_float("PRICE_OUTPUT_PER_M_TOKENS_USD", 12.0),
        voice_host=_str("VOICE_HOST", "127.0.0.1"),
        voice_port=_int("VOICE_PORT", 7860),
        trace_dir=ROOT / (_str("TRACE_DIR", "traces")),
        eval_concurrency=_int("EVAL_CONCURRENCY", 2),
        tool_retries=_int("TOOL_RETRIES", 2),
    )
