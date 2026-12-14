"""Stream a reply from Claude, chunk by chunk."""

import os
from collections.abc import AsyncIterator

from anthropic import AsyncAnthropic

MODEL = os.environ.get("NOTIFIER_MODEL", "claude-haiku")
SYSTEM = "Summarise the incident update for the on-call channel in three lines."


async def stream_reply(client: AsyncAnthropic, prompt: str) -> AsyncIterator[str]:
    async with client.messages.stream(
        model=MODEL, max_tokens=400, system=SYSTEM, messages=[{"role": "user", "content": prompt}]
    ) as stream:
        async for text in stream.text_stream:
            yield text
