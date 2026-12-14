"""LiteLLM call with a primary model and ordered fallbacks."""

import os

from litellm import completion

from writer.tools import SAVE_REPORT_SCHEMA

PRIMARY = os.environ.get("WRITER_MODEL", "anthropic/claude-sonnet")
FALLBACKS = [m for m in os.environ.get("WRITER_FALLBACKS", "openai/gpt-4o-mini,ollama/llama3").split(",") if m]


def draft(messages: list[dict]):
    return completion(
        model=PRIMARY,
        messages=messages,
        fallbacks=FALLBACKS,
        tools=[SAVE_REPORT_SCHEMA],
        num_retries=2,
    )
