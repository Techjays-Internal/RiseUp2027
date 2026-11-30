"""Command line entry point.

    python -m finance_agent chat            interactive chat
    python -m finance_agent ask "..."       one message, then exit
    python -m finance_agent seed            load the synthetic transactions
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date

from . import db
from .agents import AGENTS, DEFAULT_AGENT, get_agent
from .config import ROOT, get_settings
from .tools import ToolContext


def _today() -> date:
    override = os.getenv("FINANCE_TODAY")
    return date.fromisoformat(override) if override else date.today()


def _run_once(agent, conn, settings, text, history):
    ctx = ToolContext(conn=conn, today=_today())
    result = agent(text, ctx, settings, history=history)
    path = result.trace.save(settings.trace_dir)
    print(f"\n{result.answer}\n(trace saved to {path})\n")
    return result


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="finance_agent", description="Personal finance agent")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("chat", "ask"):
        p = sub.add_parser(name)
        p.add_argument("--agent", default=DEFAULT_AGENT, choices=sorted(AGENTS))
        if name == "ask":
            p.add_argument("message")
    sub.add_parser("seed")
    args = parser.parse_args(argv)

    settings = get_settings()
    conn = db.connect(settings.db_path)

    if args.command == "seed":
        count = db.seed(conn, ROOT / "data" / "seed_transactions.json")
        print(f"Loaded {count} synthetic transactions into {settings.db_path}")
        return 0

    agent = get_agent(args.agent)
    if args.command == "ask":
        result = _run_once(agent, conn, settings, args.message, [])
        return 0 if result.stopped == "done" else 1

    print(f"Finance agent ({args.agent}, model {settings.model}). Type a spend, paste a bank SMS, "
          "or ask a question. Ctrl+C or 'exit' to quit.\n")
    history: list[dict] = []
    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not text:
            continue
        if text.lower() in {"exit", "quit"}:
            return 0
        result = _run_once(agent, conn, settings, text, history)
        history += [{"role": "user", "content": text}, {"role": "assistant", "content": result.answer}]


if __name__ == "__main__":
    raise SystemExit(main())
