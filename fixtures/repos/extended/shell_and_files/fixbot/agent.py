"""Fix-the-tests loop on the Anthropic Messages API."""

import os

from anthropic import Anthropic

from fixbot.tools import DISPATCH, TOOL_SCHEMAS

SYSTEM = "You fix failing tests. Read code, patch it, and run the tests until they pass."


class FixAgent:
    def __init__(self, client: Anthropic | None = None) -> None:
        self.client = client or Anthropic()
        self.model = os.environ.get("FIXBOT_MODEL", "claude-sonnet")

    def step(self, messages: list[dict]):
        return self.client.messages.create(
            model=self.model, max_tokens=4096, system=SYSTEM, tools=TOOL_SCHEMAS, messages=messages
        )

    def run(self, task: str, max_turns: int = 12) -> str:
        messages = [{"role": "user", "content": task}]
        for _ in range(max_turns):
            resp = self.step(messages)
            uses = [b for b in resp.content if b.type == "tool_use"]
            if not uses:
                return resp.content[0].text
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": u.id, "content": DISPATCH[u.name](**u.input)} for u in uses
            ]})
        return "turn limit"
