"""Agent loop: model call, then getattr-based tool dispatch."""

import json

from dispatch.ollama import OllamaClient
from dispatch.toolbox import TOOLS, ToolBox


def dispatch_tool(name: str, arguments: dict | str) -> str:
    if isinstance(arguments, str):
        arguments = json.loads(arguments)
    if name.startswith("_") or not hasattr(ToolBox, name):
        return f"unknown tool: {name}"
    return json.dumps(getattr(ToolBox, name)(**arguments))


def run(question: str, client: OllamaClient | None = None, max_turns: int = 5) -> str:
    client = client or OllamaClient()
    messages = [{"role": "user", "content": question}]
    for _ in range(max_turns):
        msg = client.chat(messages, TOOLS)
        calls = msg.get("tool_calls") or []
        if not calls:
            return msg.get("content", "")
        messages.append(msg)
        for call in calls:
            fn = call["function"]
            messages.append({"role": "tool", "content": dispatch_tool(fn["name"], fn.get("arguments", {}))})
    return "turn limit"


if __name__ == "__main__":
    print(run("What role does alice have, and is localhost reachable?"))
