"""Route each question to a model picked at runtime."""

import json

from openai import OpenAI

from picker.config import pick_model, tier_for
from picker.tools import TOOLS, lookup_price


class Router:
    def __init__(self, client: OpenAI | None = None) -> None:
        self.client = client or OpenAI()

    def answer(self, question: str, history: list[dict] | None = None):
        model = pick_model(tier_for(question))
        messages = history or [{"role": "user", "content": question}]
        return self.client.chat.completions.create(model=model, messages=messages, tools=TOOLS)

    def run(self, question: str) -> str:
        messages = [{"role": "user", "content": question}]
        for _ in range(4):
            msg = self.answer(question, messages).choices[0].message
            if not msg.tool_calls:
                return msg.content
            messages.append({"role": "assistant", "tool_calls": msg.tool_calls})
            for call in msg.tool_calls:
                result = lookup_price(**json.loads(call.function.arguments))
                messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
        return "no answer"
