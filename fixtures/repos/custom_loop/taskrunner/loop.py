"""The agent loop: ask the planner, run the chosen tool, repeat."""

import json

from taskrunner.fallback import local_generate
from taskrunner.llmclient.client import InferenceClient
from taskrunner.notes import write_note

TOOLS = {"write_note": write_note}

PLANNER_PROMPT = """You are a task planner. Reply with JSON: {"tool": name, "args": {...}} or {"done": answer}.
Task: {task}
History: {history}"""


def run_loop(task: str, client: InferenceClient | None = None, max_steps: int = 8) -> str:
    client = client or InferenceClient()
    history: list[str] = []
    for _ in range(max_steps):
        prompt = PLANNER_PROMPT.replace("{task}", task).replace("{history}", "\n".join(history))
        try:
            raw = client.generate(prompt)
        except OSError:
            raw = local_generate(prompt)
        action = json.loads(raw)
        if "done" in action:
            return action["done"]
        result = TOOLS[action["tool"]](**action["args"])
        history.append(f"{action['tool']} -> {result}")
    return "step limit reached"


if __name__ == "__main__":
    import sys

    print(run_loop(" ".join(sys.argv[1:]) or "write a hello note"))
