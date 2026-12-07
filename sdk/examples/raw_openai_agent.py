"""Raw OpenAI SDK agent: a hand-written tool loop.

Captured by: the OpenAI instrumentor (L1, auto) for model calls and ``@telltale.capture``
(L3) for the tool. Session: ``telltale.session()`` (request context).

    uv run python sdk/examples/raw_openai_agent.py
"""

from __future__ import annotations

import json

import openai
from _offline import start, stop

import telltale
from telltale.testing import Reply, ToolCall

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Current weather for a city",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }
]

REPLIES = [
    Reply(
        tool_calls=[ToolCall("get_weather", {"city": "Lisbon"})], input_tokens=96, output_tokens=18
    ),
    Reply(text="It is 21°C and sunny in Lisbon.", input_tokens=140, output_tokens=12),
]


@telltale.capture(endpoint="ep_cda9a9", kind="tool")
def get_weather(city: str) -> dict:
    return {"city": city, "temp_c": 21, "sky": "sunny"}


def plan_step(client: openai.OpenAI, messages: list[dict]):
    return client.chat.completions.create(model="gpt-4o-mini", messages=messages, tools=TOOLS)


def run(base_url: str) -> str:
    client = openai.OpenAI(base_url=base_url, api_key="offline-demo", max_retries=0)
    messages: list[dict] = [{"role": "user", "content": "What's the weather in Lisbon?"}]
    for _ in range(4):
        msg = plan_step(client, messages).choices[0].message
        if not msg.tool_calls:
            return msg.content or ""
        messages.append(msg.model_dump(exclude_none=True))
        for call in msg.tool_calls:
            result = get_weather(**json.loads(call.function.arguments))
            messages.append(
                {"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)}
            )
    return "gave up"


def main() -> None:
    base_url, server = start("raw_openai_agent", REPLIES)
    try:
        with telltale.session("raw-demo"):
            print("answer:", run(base_url))
    finally:
        stop(server)


if __name__ == "__main__":
    main()
