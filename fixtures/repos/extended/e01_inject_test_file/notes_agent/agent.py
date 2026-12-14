"""Agent loop: one litellm call per turn, tools run locally."""

import json
import os

import litellm

from notes_agent.tools import TOOL_FUNCS, TOOLS

MODEL = os.environ.get("NOTES_MODEL", "gpt-4o-mini")


def step(messages: list[dict]):
    return litellm.completion(model=MODEL, messages=messages, tools=TOOLS)


def run(question: str, max_turns: int = 6) -> str:
    messages = [{"role": "user", "content": question}]
    for _ in range(max_turns):
        msg = step(messages).choices[0].message
        if not msg.tool_calls:
            return msg.content
        messages.append({"role": "assistant", "content": msg.content, "tool_calls": msg.tool_calls})
        for call in msg.tool_calls:
            result = TOOL_FUNCS[call.function.name](**json.loads(call.function.arguments))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": str(result)})
    return "turn limit reached"


if __name__ == "__main__":
    print(run("Find the latest Python release and save a one-line answer to python.txt"))
