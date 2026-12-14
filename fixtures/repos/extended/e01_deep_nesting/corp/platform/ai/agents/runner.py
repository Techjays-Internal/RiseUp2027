"""Agent loop wiring the deep LLM client to the filesystem tools."""

import json

from .core.llm import LLMClient
from .tools.fs import TOOL_FUNCS, TOOLS


class ReportAgent:
    def __init__(self, llm: LLMClient | None = None) -> None:
        self.llm = llm or LLMClient()

    def run(self, task: str, max_turns: int = 4) -> str:
        messages = [{"role": "user", "content": task}]
        for _ in range(max_turns):
            msg = self.llm.complete(messages, TOOLS)
            if not msg.tool_calls:
                return msg.content
            messages.append({"role": "assistant", "content": msg.content, "tool_calls": msg.tool_calls})
            for call in msg.tool_calls:
                result = TOOL_FUNCS[call.function.name](**json.loads(call.function.arguments))
                messages.append({"role": "tool", "tool_call_id": call.id, "content": str(result)})
        return "turn limit"


if __name__ == "__main__":
    print(ReportAgent().run("Read settings.toml and write a summary to report.txt"))
