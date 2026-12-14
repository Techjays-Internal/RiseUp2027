"""Provider factory: returns the configured chat client."""

import os

import openai


def get_client(provider: str = "openai"):
    if provider != "openai":
        raise ValueError(f"unsupported provider: {provider}")
    return openai.OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
