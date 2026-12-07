"""OpenAI-compatible client factory (talks to the local SubAPI proxy)."""
import os

import openai


def make_openai_client() -> openai.OpenAI:
    return openai.OpenAI(
        base_url=os.environ.get("OPENAI_BASE_URL"),
        api_key=os.environ.get("OPENAI_API_KEY"),
        max_retries=0,
        timeout=150,
    )


def model_name() -> str:
    return os.environ.get("OPENAI_MODEL", "claude")


PING_TIMEOUT = 20


def ping_gateway(base_url: str, api_key: str, model: str, client_factory=openai.OpenAI) -> str:
    """One short chat request to check the gateway answers; returns the model it
    reported. Raises whatever the client raises (connection, auth, unknown model)."""
    client = client_factory(base_url=base_url or None, api_key=api_key or "unset",
                            max_retries=0, timeout=PING_TIMEOUT)
    reply = client.chat.completions.create(
        # No max_tokens: the SubAPI CLI gateway rejects it.
        model=model, messages=[{"role": "user", "content": "Reply with: ok"}])
    return getattr(reply, "model", None) or model
