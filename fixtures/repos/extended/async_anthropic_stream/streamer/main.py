"""Stream a summary, then publish it."""

import asyncio
import sys

from anthropic import AsyncAnthropic

from streamer.chat import stream_reply
from streamer.publish import publish_reply


async def run(update: str, client: AsyncAnthropic | None = None) -> str:
    client = client or AsyncAnthropic()
    parts = [chunk async for chunk in stream_reply(client, update)]
    text = "".join(parts)
    await publish_reply(text)
    return text


if __name__ == "__main__":
    print(asyncio.run(run(sys.stdin.read())))
