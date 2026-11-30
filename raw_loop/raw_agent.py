"""Week 1, step 1: the agent loop by hand, no framework.

Two tools (lookup_order, check_policy), a hard step cap, and a printed trace.
Talks to the same SubAPI gateway as the main agent, through the OpenAI SDK.

    .venv/bin/python raw_loop/raw_agent.py "Where is my order A1003?" --customer C002
"""

import argparse
import json
import sys
import time
from pathlib import Path

from openai import OpenAI

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from support_agent.config import settings, require_gateway  # noqa: E402
from support_agent.store import Store  # noqa: E402

MAX_STEPS = 6

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_order",
            "description": "Look up one of the current customer's orders by id, e.g. A1002.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_policy",
            "description": "Check what the store policy allows for an order and an issue.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "issue": {
                        "type": "string",
                        "enum": ["changed_mind", "damaged", "wrong_item", "late", "not_received", "other"],
                    },
                },
                "required": ["order_id", "issue"],
            },
        },
    },
]


def run(question: str, customer_id: str) -> str:
    store = Store(customer_id)
    client = OpenAI(base_url=settings.base_url, api_key=settings.api_key, max_retries=0, timeout=300)
    messages = [
        {"role": "system", "content": "You are a support agent for an online store. Use the tools to answer. Be brief."},
        {"role": "user", "content": question},
    ]
    for step in range(1, MAX_STEPS + 1):
        t0 = time.perf_counter()
        resp = client.chat.completions.create(model=settings.model, messages=messages, tools=TOOLS)
        ms = int((time.perf_counter() - t0) * 1000)
        msg = resp.choices[0].message
        u = resp.usage
        print(f"[step {step}] model call {ms} ms, tokens in={u.prompt_tokens} out={u.completion_tokens}")
        if not msg.tool_calls:
            return msg.content or ""
        # The assistant turn that asked for the tools must go back into the history first.
        messages.append({
            "role": "assistant",
            "content": msg.content,
            "tool_calls": [tc.model_dump() for tc in msg.tool_calls],
        })
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments)  # SubAPI does not validate argument schemas
                if tc.function.name == "lookup_order":
                    result = store.lookup_order(args["order_id"])
                elif tc.function.name == "check_policy":
                    result = store.check_policy(args["order_id"], args["issue"])
                else:
                    result = {"error": f"unknown tool {tc.function.name}"}
            except (KeyError, json.JSONDecodeError) as e:
                result = {"error": f"bad arguments: {e}"}
            print(f"[step {step}] tool {tc.function.name}({tc.function.arguments}) -> {json.dumps(result)[:200]}")
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result)})
    return f"(stopped: hit the {MAX_STEPS}-step cap)"


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("question")
    p.add_argument("--customer", default="C001")
    a = p.parse_args()
    require_gateway()
    print("\nAGENT:", run(a.question, a.customer))
