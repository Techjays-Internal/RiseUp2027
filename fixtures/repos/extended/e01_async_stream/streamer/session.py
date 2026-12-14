"""Stream a reply and persist the transcript."""

import asyncio

from streamer.stream import stream_tokens
from streamer.transcript import write_transcript


async def record(prompt: str, path: str) -> int:
    parts: list[str] = []
    async for token in stream_tokens(prompt):
        parts.append(token)
    text = f"user: {prompt}\nassistant: {''.join(parts)}\n"
    return await asyncio.to_thread(write_transcript, path, text)


if __name__ == "__main__":
    n = asyncio.run(record("Say hello in five words.", "out/transcript.txt"))
    print(f"wrote {n} characters")
