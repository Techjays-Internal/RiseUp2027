"""Custom-loop agent with an in-house model client.

Captured by: ``@telltale.capture`` (L3) with a ``parse=`` mapping from ``telltale.yaml`` for
the in-house client's response shape, and the OpenAI instrumentor (L1) for ``ask_model``,
which is *not* in the manifest, so its span is tagged ``unfitted`` with its call site.
Session: none set, so one UUID is generated for the run.

    uv run python sdk/examples/custom_loop_agent.py
"""

from __future__ import annotations

import json
import urllib.request

import openai
from _offline import start, stop

import telltale
from telltale.testing import Reply

REPLIES = [
    Reply(text="Category: billing", input_tokens=64, output_tokens=4),
    Reply(
        text="Sorry about the double charge; a refund is on its way.",
        input_tokens=88,
        output_tokens=14,
    ),
    Reply(text="Looks resolved.", input_tokens=40, output_tokens=3),
]
BASE_URL = ""


@telltale.capture(endpoint="ep_0e1b23", kind="tool")
def read_ticket(ticket_id: str) -> str:
    return "I was charged twice for my subscription this month."


@telltale.capture(endpoint="ep_89ae41", kind="llm", parse="custom_client")
def call_inhouse_model(prompt: str) -> dict:
    """In-house HTTP client returning a raw dict (unknown to any instrumentor)."""
    body = json.dumps({"model": "inhouse-7b", "messages": [{"role": "user", "content": prompt}]})
    req = urllib.request.Request(
        BASE_URL + "/chat/completions",
        data=body.encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


@telltale.capture(endpoint="ep_b05d2b", kind="tool")
def send_reply(ticket_id: str, text: str) -> bool:
    return True


def ask_model(prompt: str) -> str:
    client = openai.OpenAI(base_url=BASE_URL, api_key="offline-demo", max_retries=0)
    resp = client.chat.completions.create(
        model="gpt-4o-mini", messages=[{"role": "user", "content": prompt}]
    )
    return resp.choices[0].message.content or ""


def main() -> None:
    global BASE_URL
    BASE_URL, server = start("custom_loop_agent", REPLIES)
    try:
        ticket = read_ticket("T-77")
        category = call_inhouse_model(f"Classify: {ticket}")["choices"][0]["message"]["content"]
        reply = call_inhouse_model(f"Reply to: {ticket}")["choices"][0]["message"]["content"]
        send_reply("T-77", reply)
        verdict = ask_model(f"Did this resolve it? {reply}")
        print(category)
        print("reply:", reply)
        print("check:", verdict)
    finally:
        stop(server)


if __name__ == "__main__":
    main()
