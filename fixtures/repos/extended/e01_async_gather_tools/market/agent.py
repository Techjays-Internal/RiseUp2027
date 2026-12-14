"""Async agent loop: one awaited model call per turn, tools run concurrently."""

import asyncio
import json
import os

from openai import AsyncOpenAI

from market.schemas import TOOL_SCHEMAS
from market.tools import TOOL_FUNCS

MODEL = os.environ.get("MARKET_MODEL", "gpt-4o-mini")


class MarketAgent:
    def __init__(self, client: AsyncOpenAI | None = None) -> None:
        self.client = client or AsyncOpenAI()

    async def step(self, messages: list[dict]):
        return await self.client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOL_SCHEMAS
        )

    async def _run_tool(self, call) -> dict:
        result = await TOOL_FUNCS[call.function.name](**json.loads(call.function.arguments))
        return {"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)}

    async def run(self, question: str, max_turns: int = 5) -> str:
        messages = [{"role": "user", "content": question}]
        for _ in range(max_turns):
            msg = (await self.step(messages)).choices[0].message
            if not msg.tool_calls:
                return msg.content
            messages.append({"role": "assistant", "content": msg.content, "tool_calls": msg.tool_calls})
            messages.extend(await asyncio.gather(*(self._run_tool(c) for c in msg.tool_calls)))
        return "turn limit"


if __name__ == "__main__":
    print(asyncio.run(MarketAgent().run("How is ACME stock doing and what is the news?")))
