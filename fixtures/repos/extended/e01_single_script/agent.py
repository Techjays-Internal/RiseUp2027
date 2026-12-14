"""Single-file agent: OpenAI Responses API with one shell tool (git log)."""

import os
import subprocess

from openai import OpenAI

MODEL = os.environ.get("GITLOG_MODEL", "gpt-4o-mini")

TOOLS = [
    {
        "type": "function",
        "name": "git_log",
        "description": "Show the 5 most recent commits of the current repository.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    }
]


def git_log() -> str:
    """Run `git log -n 5` and return its output."""
    result = subprocess.run(["git", "log", "-n", "5"], capture_output=True, text=True, check=False)
    return result.stdout or result.stderr


def call_model(client, input_items: list):
    return client.responses.create(model=MODEL, input=input_items, tools=TOOLS)


def run(question: str, client=None, max_turns: int = 4) -> str:
    client = client or OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    input_items = [{"role": "user", "content": question}]
    for _ in range(max_turns):
        response = call_model(client, input_items)
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            return response.output_text
        input_items += list(response.output)
        for call in calls:
            input_items.append({"type": "function_call_output", "call_id": call.call_id, "output": git_log()})
    return "turn limit"


if __name__ == "__main__":
    print(run("Summarise the latest commits in this repo."))
