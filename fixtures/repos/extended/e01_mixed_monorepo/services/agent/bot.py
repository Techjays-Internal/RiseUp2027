"""Support bot: one Anthropic call per turn, one in-memory tool (get_ticket)."""

import json
import os

import anthropic

MODEL = os.environ.get("BOT_MODEL", "claude-sonnet-4-5")

TICKETS = {
    "T-100": {"status": "open", "title": "Cannot reset password"},
    "T-101": {"status": "closed", "title": "Invoice typo"},
}

TOOLS = [
    {
        "name": "get_ticket",
        "description": "Look up a support ticket by id.",
        "input_schema": {
            "type": "object",
            "properties": {"ticket_id": {"type": "string"}},
            "required": ["ticket_id"],
        },
    }
]


def get_ticket(ticket_id: str) -> dict:
    """Return ticket data from the in-memory store."""
    return TICKETS.get(ticket_id, {"error": "not found"})


def ask_model(client, messages: list[dict]):
    return client.messages.create(model=MODEL, max_tokens=512, messages=messages, tools=TOOLS)


def run(question: str, client=None, max_turns: int = 4) -> str:
    client = client or anthropic.Anthropic()
    messages = [{"role": "user", "content": question}]
    for _ in range(max_turns):
        resp = ask_model(client, messages)
        uses = [b for b in resp.content if b.type == "tool_use"]
        if not uses:
            return "".join(b.text for b in resp.content if b.type == "text")
        messages.append({"role": "assistant", "content": resp.content})
        results = [
            {"type": "tool_result", "tool_use_id": u.id, "content": json.dumps(get_ticket(**u.input))}
            for u in uses
        ]
        messages.append({"role": "user", "content": results})
    return "turn limit"


if __name__ == "__main__":
    print(run("What is the status of T-100?"))
