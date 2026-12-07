"""Tool-calling loop dispatching to Toolbox methods."""

import json
import os

from openai import OpenAI

from shop.toolbox import Toolbox

SYSTEM = "You are a shop assistant. Search before adding items to the cart."


class ShopAgent:
    def __init__(self, client: OpenAI | None = None, toolbox: Toolbox | None = None) -> None:
        self.client = client or OpenAI()
        self.toolbox = toolbox or Toolbox()
        self.tools = self.toolbox.registry()

    def _complete(self, messages: list[dict]):
        return self.client.chat.completions.create(
            model=os.environ.get("SHOP_MODEL", "gpt-4o-mini"), messages=messages, tools=Toolbox.SCHEMAS
        )

    def chat(self, text: str, max_turns: int = 6) -> str:
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]
        for _ in range(max_turns):
            msg = self._complete(messages).choices[0].message
            if not msg.tool_calls:
                return msg.content
            messages.append({"role": "assistant", "tool_calls": msg.tool_calls})
            for call in msg.tool_calls:
                result = self.tools[call.function.name](**json.loads(call.function.arguments))
                messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
        return "turn limit"
