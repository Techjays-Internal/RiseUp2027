"""Agent loop: one messages.create call per turn, tools run locally."""

import json
import os

import anthropic

from agent.tools import TOOL_FUNCS, TOOLS

MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-4-5")


def step(client, messages: list[dict]):
    return client.messages.create(model=MODEL, max_tokens=1024, tools=TOOLS, messages=messages)


def run(question: str, client=None, max_turns: int = 5) -> str:
    client = client or anthropic.Anthropic()
    messages = [{"role": "user", "content": question}]
    for _ in range(max_turns):
        resp = step(client, messages)
        uses = [b for b in resp.content if b.type == "tool_use"]
        if not uses:
            return "".join(b.text for b in resp.content if b.type == "text")
        messages.append({"role": "assistant", "content": resp.content})
        results = [
            {
                "type": "tool_result",
                "tool_use_id": u.id,
                "content": json.dumps(TOOL_FUNCS[u.name](**u.input)),
            }
            for u in uses
        ]
        messages.append({"role": "user", "content": results})
    return "turn limit"


if __name__ == "__main__":
    print(run("Delete all stale records and tell me how many were removed."))
