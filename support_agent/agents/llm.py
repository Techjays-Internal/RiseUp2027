"""LLM access through an OpenAI-compatible endpoint (SubAPI by default)."""

from __future__ import annotations

from urllib.parse import urlparse

import httpx
import openai
from langchain_openai import ChatOpenAI

from ..config import Settings

LOCAL_HOSTS = {"127.0.0.1", "localhost"}


def is_local_gateway(settings: Settings) -> bool:
    return urlparse(settings.llm_base_url).hostname in LOCAL_HOSTS


def gateway_health(settings: Settings) -> tuple[bool, str]:
    """Check SubAPI is up and not paused. Remote providers are not probed."""
    if not is_local_gateway(settings):
        return True, f"remote provider at {settings.llm_base_url} (not probed)"
    root = settings.llm_base_url.removesuffix("/v1")
    try:
        data = httpx.get(f"{root}/health", timeout=3).json()
    except Exception:
        return False, (f"SubAPI is not reachable at {root}. Start it in another terminal: "
                       "cd ../subAPI && npm start  (see README, step 1).")
    paused = data.get("paused_providers") or {}
    if paused:
        return False, f"SubAPI is up but paused (usage limit): {paused}"
    return True, f"SubAPI ok at {root} (active={data.get('active_requests')}, queued={data.get('queued_requests')})"


def chat_model(settings: Settings, model: str | None = None) -> ChatOpenAI:
    """LangChain chat model. SubAPI rejects temperature/max_tokens/seed, so none are set."""
    return ChatOpenAI(model=model or settings.agent_model, base_url=settings.llm_base_url,
                      api_key=settings.llm_api_key, timeout=settings.llm_timeout_s,
                      max_retries=1)  # SubAPI advises few retries: each one spends allowance


def openai_client(settings: Settings) -> openai.OpenAI:
    return openai.OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key,
                         timeout=settings.llm_timeout_s, max_retries=1)


def explain_llm_error(e: Exception, settings: Settings) -> str:
    """Turn a provider failure into one actionable sentence."""
    if isinstance(e, openai.APIConnectionError):
        return gateway_health(settings)[1]
    if isinstance(e, openai.RateLimitError):
        retry = e.response.headers.get("retry-after", "?") if e.response is not None else "?"
        return f"LLM usage limit or queue full (429). Retry after {retry}s."
    if isinstance(e, openai.APIStatusError):
        return f"LLM gateway returned {e.status_code}: {e.message}"
    return f"LLM call failed: {type(e).__name__}: {e}"
