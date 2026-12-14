"""Agent loop. The model call goes through a functools.partial stored as self._create."""

import functools
import json
import os

from openai import OpenAI

from tools import TOOLS
from tools.registry import schemas

MODEL = os.environ.get("AGENT_MODEL", "gpt-4o-mini")


class Agent:
    def __init__(self, client=None) -> None:
        client = client or OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
        self._create = functools.partial(client.chat.completions.create, model=MODEL)

    def complete(self, messages: list[dict]):
        return self._create(messages=messages, tools=schemas())

    def run(self, question: str, max_turns: int = 5) -> str:
        messages = [{"role": "user", "content": question}]
        for _ in range(max_turns):
            msg = self.complete(messages).choices[0].message
            if not msg.tool_calls:
                return msg.content
            messages.append({"role": "assistant", "content": msg.content, "tool_calls": msg.tool_calls})
            for call in msg.tool_calls:
                result = TOOLS[call.function.name]["fn"](**json.loads(call.function.arguments))
                messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
        return "turn limit"


if __name__ == "__main__":
    print(Agent().run("How much is 120 USD in EUR, times 3?"))
