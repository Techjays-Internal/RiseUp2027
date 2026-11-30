"""Chat model access through SubAPI (an OpenAI-compatible local gateway)."""

from __future__ import annotations

import httpx
from langchain_openai import ChatOpenAI

from app.core.config import settings


def get_chat_model() -> ChatOpenAI:
    return ChatOpenAI(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        timeout=settings.llm_timeout_s,
        max_retries=0,  # SubAPI advice: don't burn subscription allowance on retries
        use_responses_api=False,  # SubAPI implements Chat Completions only
    )


async def ping() -> bool:
    """True if the gateway answers /health. Makes no model request."""
    url = settings.llm_base_url.rstrip("/").removesuffix("/v1") + "/health"
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            return (await client.get(url, headers=headers)).status_code == 200
    except httpx.HTTPError:
        return False
