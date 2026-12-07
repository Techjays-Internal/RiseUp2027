"""LiteLLM chat loop, sync and async."""

import json
import os

import litellm

from mathbot.calculator import CALCULATOR_SCHEMA, calculator

MODEL = os.environ.get("MATHBOT_MODEL", "anthropic/claude-haiku")


class Bot:
    def __init__(self, model: str = MODEL) -> None:
        self.model = model

    def reply(self, messages: list[dict]) -> str:
        resp = litellm.completion(model=self.model, messages=messages, tools=[CALCULATOR_SCHEMA])
        msg = resp.choices[0].message
        for call in msg.tool_calls or []:
            value = calculator(**json.loads(call.function.arguments))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": str(value)})
            return self.reply(messages)
        return msg.content

    async def areply(self, messages: list[dict]) -> str:
        resp = await litellm.acompletion(model=self.model, messages=messages)
        return resp.choices[0].message.content
