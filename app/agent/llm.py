"""The ONLY place that knows which LLM we use. Change .env to swap models:

    LLM_PROVIDER=anthropic   LLM_MODEL=claude-opus-5-5 | claude-sonnet-5-5 | claude-haiku-5-5
    LLM_PROVIDER=ollama      LLM_MODEL=qwen2.5:7b
"""
from langchain_core.language_models import BaseChatModel

from app.config import Settings, get_settings


def get_chat_model(settings: Settings | None = None) -> BaseChatModel:
    s = settings or get_settings()
    provider = s.llm_provider.lower()

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic  # uses the official `anthropic` SDK
        if not s.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is missing in .env")
        kwargs = {}
        if s.llm_model in ("claude-opus-5-5", "claude-sonnet-5-5"):
            # If a safety classifier declines a request, the API retries on a
            # suitable fallback model automatically instead of failing.
            kwargs = {"betas": ["server-side-fallback-2026-07-01"],
                      "model_kwargs": {"fallbacks": "default"}}
        return ChatAnthropic(
            model=s.llm_model, api_key=s.anthropic_api_key, max_tokens=16000,
            output_config={"effort": s.llm_effort}, max_retries=2, timeout=120, **kwargs,
        )

    if provider == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=s.llm_model, base_url=s.ollama_base_url, temperature=0)

    raise ValueError(f"Unknown LLM_PROVIDER '{s.llm_provider}' (use 'anthropic' or 'ollama')")


def bind_tools(llm: BaseChatModel, tools: list) -> BaseChatModel:
    """One tool call at a time keeps the confirm-before-write flow simple."""
    try:
        return llm.bind_tools(tools, parallel_tool_calls=False)
    except TypeError:  # providers that don't support the flag
        return llm.bind_tools(tools)
