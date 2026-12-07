"""Draft a report and let the model save it."""

import json
import sys

from writer.llm import draft
from writer.tools import save_report

SYSTEM = "Write a concise weekly status report from the notes, then call save_report."


def write_report(notes: str, max_turns: int = 3) -> str:
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": notes}]
    for _ in range(max_turns):
        msg = draft(messages).choices[0].message
        if not msg.tool_calls:
            return msg.content
        messages.append({"role": "assistant", "tool_calls": msg.tool_calls})
        for call in msg.tool_calls:
            path = save_report(**json.loads(call.function.arguments))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": path})
    return "turn limit"


if __name__ == "__main__":
    print(write_report(sys.stdin.read()))
