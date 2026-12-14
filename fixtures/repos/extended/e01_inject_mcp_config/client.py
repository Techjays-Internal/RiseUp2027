"""Minimal Anthropic client that answers questions about support tickets."""

import os

import anthropic

MODEL = os.environ.get("TICKETS_MODEL", "claude-sonnet-4-5")
SYSTEM = "You are a support assistant. Answer briefly."


def ask(question: str, client=None) -> str:
    client = client or anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL,
        max_tokens=512,
        system=SYSTEM,
        messages=[{"role": "user", "content": question}],
    )
    return resp.content[0].text


if __name__ == "__main__":
    print(ask("Which tickets are open?"))
