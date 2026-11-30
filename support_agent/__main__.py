"""Chat with the agent in the terminal.

    .venv/bin/python -m support_agent --customer C001
    .venv/bin/python -m support_agent --customer C002 --variant no_emotion

You play the customer. When the agent wants to refund or give credit, you are
asked to approve it (standing in for the supervisor). Type 'quit' to end.
Each run's trace is written to runs/<run_id>.jsonl.
"""

import argparse
import asyncio

from .agent import SupportSession
from .config import require_gateway, settings
from .emotion import rules_summary


def approve_in_terminal(tool: str, args: dict) -> bool:
    return input(f"  [approval] {tool} {args} - approve? [y/N] ").strip().lower() == "y"


def emotion_line(r, g) -> str:
    return f"  [emotion] {r.emotion}/{r.intensity} tactics={r.pressure_tactics} wants_human={r.wants_human} -> {rules_summary(g)}"


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--customer", default="C001", help="C001, C002 or C003 (see data/orders.json)")
    p.add_argument("--variant", default="full", choices=["full", "no_emotion", "agreeable"])
    a = p.parse_args()
    require_gateway()
    s = SupportSession(a.customer, a.variant, approver=approve_in_terminal)
    print(f"Support chat ({settings.model} via {settings.base_url}), customer {a.customer}. Trace: {s.tracer.path}")
    while True:
        msg = input("\nyou> ").strip()
        if msg.lower() in ("quit", "exit", ""):
            break
        reply = await s.turn(msg)
        r, g = s.reads[-1], s.guidances[-1]
        if r:
            print(emotion_line(r, g))
        print(f"agent> {reply}")
    print("outcome:", s.close())
    print("trace:", s.tracer.path)


if __name__ == "__main__":
    asyncio.run(main())
