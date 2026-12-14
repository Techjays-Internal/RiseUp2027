"""Agent loop: one model call per turn, requested tools run in a thread pool."""

import os
from concurrent.futures import ThreadPoolExecutor

import anthropic

from lintbot.tools import TOOL_FUNCS, TOOLS

MODEL = os.environ.get("LINTBOT_MODEL", "claude-sonnet-4-5")
SYSTEM = "You fix ruff findings. Read the file, then write a corrected version."


class LintAgent:
    def __init__(self, client=None) -> None:
        self.client = client or anthropic.Anthropic()

    def step(self, messages: list[dict]):
        return self.client.messages.create(
            model=MODEL, max_tokens=2048, system=SYSTEM, tools=TOOLS, messages=messages
        )

    def _run_tool(self, block) -> dict:
        try:
            out = TOOL_FUNCS[block.name](**block.input)
            return {"type": "tool_result", "tool_use_id": block.id, "content": str(out)}
        except Exception as exc:  # report failures to the model
            return {"type": "tool_result", "tool_use_id": block.id, "content": f"error: {exc}", "is_error": True}

    def run(self, task: str, max_turns: int = 6) -> str:
        messages = [{"role": "user", "content": task}]
        for _ in range(max_turns):
            resp = self.step(messages)
            calls = [b for b in resp.content if b.type == "tool_use"]
            if not calls:
                return "".join(b.text for b in resp.content if b.type == "text")
            messages.append({"role": "assistant", "content": resp.content})
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(self._run_tool, calls))
            messages.append({"role": "user", "content": results})
        return "turn limit"


if __name__ == "__main__":
    print(LintAgent().run("Lint and fix src/example.py"))
