"""Agent loop on the Anthropic Messages API."""

from anthropic import Anthropic

from devbot.tools import DISPATCH, TOOL_SCHEMAS

SYSTEM_PROMPT = "You are a coding agent. Work only inside the workspace. Run tests before finishing."


class DevAgent:
    def __init__(self, client: Anthropic | None = None) -> None:
        self.client = client or Anthropic()

    def run(self, task: str, max_turns: int = 10) -> str:
        messages = [{"role": "user", "content": task}]
        for _ in range(max_turns):
            resp = self.client.messages.create(
                model="claude-sonnet", max_tokens=2048, system=SYSTEM_PROMPT, tools=TOOL_SCHEMAS, messages=messages
            )
            uses = [b for b in resp.content if b.type == "tool_use"]
            if not uses:
                return resp.content[0].text
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": u.id, "content": DISPATCH[u.name](**u.input)} for u in uses
            ]})
        return "turn limit"
