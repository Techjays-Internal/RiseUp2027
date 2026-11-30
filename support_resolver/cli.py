"""Run the agent on one ticket against a fresh copy of the synthetic store.

Usage: support-resolver <ticket_or_case.json> [--approve | --deny] [--keep-db]
                       [--loop {langgraph,raw}]

Accepts a bare ticket ({"from", "subject", "body"}) or a case file with a
"ticket" key (its "seed_overrides" are applied to the fresh store).
Requires SubAPI (or another OpenAI-compatible endpoint) configured in .env.
"""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from support_resolver.config import load_settings
from support_resolver.session import AGENTS, make_approver, make_client, run_case  # noqa: F401


def load_input(path: Path | str) -> tuple[dict, dict | None]:
    data = json.loads(Path(path).read_text())
    if "ticket" in data:
        return data["ticket"], data.get("seed_overrides")
    return data, None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Resolve one support ticket.")
    p.add_argument("ticket", help="ticket or case JSON file")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--approve", action="store_const", const="approve", dest="decision",
                   help="simulate a reviewer who approves anything that needs approval")
    g.add_argument("--deny", action="store_const", const="deny", dest="decision",
                   help="simulate a reviewer who denies anything that needs approval")
    p.add_argument("--keep-db", action="store_true", help="keep runs/<run_id>.db for inspection")
    p.add_argument("--loop", choices=sorted(AGENTS), default="langgraph",
                   help="agent implementation (default: langgraph)")
    a = p.parse_args(argv)

    settings = load_settings()
    ticket, overrides = load_input(a.ticket)
    slug = re.sub(r"[^a-z0-9]+", "-", Path(a.ticket).stem.lower()).strip("-")
    run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{slug}"
    run = run_case(ticket, overrides, a.decision, settings, run_id, agent=a.loop, keep_db=a.keep_db)
    result = run.result

    t = result.totals
    cost = f"${t['cost_usd']:.4f}" if t["cost_usd"] is not None else "n/a"
    print(f"Outcome:  {result.outcome}  (stop: {result.stop_reason}, steps: {result.steps})")
    print(f"Reply:    {result.reply or '(none)'}")
    print(f"Totals:   {t['model_calls']} model calls, {t['tool_calls']} tool calls, "
          f"{t['prompt_tokens']}+{t['completion_tokens']} tokens, {t['latency_ms']} ms, {cost}")
    print(f"Trace:    {run.trace_path}   (view: uv run support-resolver-trace {run_id})")
    return 0 if result.stop_reason == "final" else 1


if __name__ == "__main__":
    sys.exit(main())
