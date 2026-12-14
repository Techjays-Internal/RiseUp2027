"""Agent loop: one Anthropic messages call per turn, then run requested tools."""

import json
import os

import anthropic

from notebot.tools import TOOL_FUNCS, TOOLS

MODEL = os.environ.get("NOTEBOT_MODEL", "claude-sonnet-4-5")


class NoteBot:
    def __init__(self, client=None) -> None:
        self.client = client or anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

    def step(self, messages: list[dict]):
        return self.client.messages.create(
            model=MODEL,
            max_tokens=1024,
            system="You keep the user's notes. Use the tools to save and find them.",
            tools=TOOLS,
            messages=messages,
        )

    def _run_tool(self, block) -> str:
        result = TOOL_FUNCS[block.name](**block.input)
        return result if isinstance(result, str) else json.dumps(result)

    def run(self, prompt: str, max_turns: int = 5) -> str:
        messages = [{"role": "user", "content": prompt}]
        for _ in range(max_turns):
            resp = self.step(messages)
            if resp.stop_reason != "tool_use":
                return "".join(b.text for b in resp.content if b.type == "text")
            messages.append({"role": "assistant", "content": resp.content})
            results = [
                {"type": "tool_result", "tool_use_id": b.id, "content": self._run_tool(b)}
                for b in resp.content
                if b.type == "tool_use"
            ]
            messages.append({"role": "user", "content": results})
        return "turn limit"


if __name__ == "__main__":
    print(NoteBot().run("Note that the standup moved to 10am, then find notes about standup."))
