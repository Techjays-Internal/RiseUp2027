"""Async generator that streams tokens from litellm."""

import os
from collections.abc import AsyncIterator

import litellm

MODEL = os.environ.get("STREAM_MODEL", "gpt-4o-mini")


async def stream_tokens(prompt: str) -> AsyncIterator[str]:
    response = await litellm.acompletion(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        stream=True,
    )
    async for chunk in response:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta
