"""Async agent loop: one awaited model call per turn, tools looked up in the registry."""

import asyncio
import json
import os

from anthropic import AsyncAnthropic

from agent.registry import TOOL_FUNCS, TOOLS

MODEL = os.environ.get("ASSISTANT_MODEL", "claude-sonnet-4-5")


async def call_model(client: AsyncAnthropic, messages: list[dict]):
    return await client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system="You are a scheduling assistant. Use tools to book events and send emails.",
        messages=messages,
        tools=TOOLS,
    )


async def run_agent(prompt: str, client: AsyncAnthropic | None = None, max_turns: int = 5) -> str:
    client = client or AsyncAnthropic()
    messages: list[dict] = [{"role": "user", "content": prompt}]
    for _ in range(max_turns):
        response = await call_model(client, messages)
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")
        messages.append({"role": "assistant", "content": response.content})
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            output = await TOOL_FUNCS[block.name](**block.input)
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(output)})
        messages.append({"role": "user", "content": results})
    return "turn limit reached"


if __name__ == "__main__":
    print(asyncio.run(run_agent("Book 'Standup' at 2026-01-05T09:00 and email bob@example.com about it.")))
