"""Support agent loop: one model call per turn, then run requested tools."""

import json
import os

from openai import OpenAI

from support import tools

MODEL = os.environ.get("SUPPORT_MODEL", "gpt-4o-mini")
SYSTEM = "You are a polite customer-support agent. Use the tools for order questions."


class SupportAgent:
    def __init__(self, client: OpenAI | None = None) -> None:
        self.client = client or OpenAI()

    def step(self, messages: list[dict]):
        return self.client.chat.completions.create(model=MODEL, messages=messages, tools=tools.TOOLS)

    def run(self, question: str, max_turns: int = 5) -> str:
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
        for _ in range(max_turns):
            msg = self.step(messages).choices[0].message
            if not msg.tool_calls:
                return msg.content
            messages.append({"role": "assistant", "content": msg.content, "tool_calls": msg.tool_calls})
            for call in msg.tool_calls:
                result = tools.TOOL_FUNCS[call.function.name](**json.loads(call.function.arguments))
                messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
        return "turn limit reached"


if __name__ == "__main__":
    print(SupportAgent().run("Please cancel order A100."))
