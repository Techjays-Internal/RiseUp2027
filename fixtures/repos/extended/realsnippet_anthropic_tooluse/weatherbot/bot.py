"""Adapted from the anthropic-sdk-python tool-use example (MIT); see README.md."""

import os

from anthropic import Anthropic

from weatherbot.tools import get_weather, tools

MODEL = os.environ.get("WEATHERBOT_MODEL", "claude-sonnet")

client = Anthropic(
    api_key=os.environ.get("ANTHROPIC_API_KEY"),
)


def ask_weather(question: str) -> str:
    user_message = {"role": "user", "content": question}
    message = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[user_message],
        tools=tools,
    )
    if message.stop_reason != "tool_use":
        return message.content[0].text
    tool = next(c for c in message.content if c.type == "tool_use")
    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[
            user_message,
            {"role": message.role, "content": message.content},
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": tool.id,
                        "content": [{"type": "text", "text": get_weather(**tool.input)}],
                    }
                ],
            },
        ],
        tools=tools,
    )
    return response.content[0].text


if __name__ == "__main__":
    print(ask_weather("What is the weather in San Francisco?"))
