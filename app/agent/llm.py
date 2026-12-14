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
        # Long chats: once a request is over CONTEXT_TRIGGER_TOKENS, the API clears the oldest
        # tool results itself and keeps the most recent ones. Done server-side on purpose:
        # trimming old messages in our own code would edit the history, which invalidates
        # Claude Opus 5.5's saved thinking blocks (a 400 on newer accounts) and the cache.
        betas = ["context-management-2025-06-27"]
        kwargs = {"context_management": {"edits": [{
            "type": "clear_tool_uses_20250919",
            "trigger": {"type": "input_tokens", "value": s.context_trigger_tokens},
            "keep": {"type": "tool_uses", "value": s.context_keep_tool_uses},
            "clear_at_least": {"type": "input_tokens", "value": s.context_clear_at_least},  # worth the cache rewrite
        }]}}
        if s.llm_model in ("claude-opus-5-5", "claude-sonnet-5-5"):
            # If a safety classifier declines a request, the API retries on a
            # suitable fallback model automatically instead of failing.
            betas.append("server-side-fallback-2026-07-01")
            kwargs["model_kwargs"] = {"fallbacks": "default"}
        return ChatAnthropic(betas=betas,
            model=s.llm_model, api_key=s.anthropic_api_key, max_tokens=16000,
            output_config={"effort": s.llm_effort},
            # The Anthropic SDK retries timeouts, 429s and 5xx itself, with exponential backoff + jitter.
            max_retries=s.llm_max_retries, timeout=s.llm_timeout_s, **kwargs,
        )

    if provider == "ollama":
        from langchain_ollama import ChatOllama
        # Local models are slow on CPU, so they get 3x the time limit. Retries are added in bind_tools().
        return ChatOllama(model=s.llm_model, base_url=s.ollama_base_url, temperature=0,
                          client_kwargs={"timeout": s.llm_timeout_s * 3})

    if provider == "subapi":
        # DEVELOPMENT / EVALS ONLY. A local SubAPI gateway (github.com/arjun-techjays/subAPI) runs
        # `claude -p` on the developer's Claude subscription behind an OpenAI-style endpoint. Tool
        # calls are EMULATED by the gateway (schemas go into the prompt), and there is no prompt
        # caching, so results are a separate eval track, not comparable to LLM_PROVIDER=anthropic.
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=s.llm_model, base_url=s.subapi_base_url, api_key=s.subapi_api_key,
                          reasoning_effort=s.llm_effort, timeout=s.llm_timeout_s * 5,
                          max_retries=s.llm_max_retries)

    raise ValueError(f"Unknown LLM_PROVIDER '{s.llm_provider}' (use 'anthropic', 'ollama' or 'subapi')")


def bind_tools(llm: BaseChatModel, tools: list) -> BaseChatModel:
    """One tool call at a time keeps the confirm-before-write flow simple.
    Only Claude gets the flag: ChatOllama accepts it at bind time but the Ollama client
    rejects it on every call (TypeError: unexpected keyword 'parallel_tool_calls'), so a
    try/except around bind_tools() never catches it. Found by re-testing Ollama on 8 Dec."""
    if type(llm).__name__ in ("ChatAnthropic", "ChatOpenAI"):  # ChatOpenAI = the SubAPI eval route
        bound = llm.bind_tools(tools, parallel_tool_calls=False)
    else:
        bound = llm.bind_tools(tools)
    if type(llm).__name__ == "ChatOllama":
        # The Ollama client has no built-in retries, so LangChain adds them (exponential backoff + jitter).
        bound = bound.with_retry(stop_after_attempt=get_settings().llm_max_retries + 1,
                                 wait_exponential_jitter=True)
    return bound


def friendly_error(e: Exception) -> str:
    """What the user sees when a model call still fails after all retries.
    No stack traces: a plain reason and what to do next."""
    name, text = type(e).__name__, str(e).lower()
    if "timeout" in name.lower() or "timed out" in text:
        return "The AI service did not answer in time, even after retrying. Please try again in a minute."
    if "ratelimit" in name.lower() or "429" in text or "overloaded" in text:
        return "The AI service is busy right now (rate limit). Please wait a minute and try again."
    if "connection" in name.lower() or "connect" in text:
        return "Could not reach the AI service. Check the internet connection (or that Ollama is running) and try again."
    if "authentication" in name.lower() or "401" in text or "api key" in text:
        return "The AI service rejected the API key. Check ANTHROPIC_API_KEY in .env."
    if "recursion" in name.lower():
        return "The assistant took too many steps on this request and was stopped. Try asking in smaller parts."
    return f"The assistant could not complete the request ({name}). Please try again."
