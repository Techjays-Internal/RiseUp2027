"""Run the complaint desk agent on one complaint.

Examples:
  uv run python run.py --guest 304 --text "No hot water in my room since morning."
  uv run python run.py --guest G101 --text "Still no hot water!" --now 2026-12-07T12:15
  uv run python run.py --guest G106 --file complaint.txt
  uv run python run.py --resolve LKV-0105
  uv run python run.py --list
  uv run python run.py --reset
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from hotel_agent.config import ROOT
from hotel_agent.graph import run_complaint
from hotel_agent.store import TicketStore, parse_time

STATE_FILE = ROOT / "state" / "tickets.json"
DEMO_NOW = "2026-12-07T10:15"  # the mock data is set on 7 Dec 2026; use --now to move the clock
SUPPORTED_FILES = {".txt", ".eml", ".md"}


def read_complaint(args: argparse.Namespace) -> str:
    if args.text:
        return args.text
    path = Path(args.file)
    if path.suffix.lower() not in SUPPORTED_FILES:
        sys.exit(f"Unsupported file type {path.suffix}. Supported: {', '.join(sorted(SUPPORTED_FILES))}")
    return path.read_text(errors="replace")


def print_ticket_table(store: TicketStore) -> None:
    for t in sorted(store.tickets.values(), key=lambda t: t["ticket_id"]):
        print(f"{t['ticket_id']}  {t['guest_id']}  room {t['room'] or '-':>4}  {t['issue_code']:<20} {t['status']:<9} "
              f"{t['severity']}  escalate={t['escalate_to']:<15} due {t['due_by']}  reports={t['reports']}")


def main() -> None:
    p = argparse.ArgumentParser(description="Lakeview Hotel complaint desk agent")
    p.add_argument("--guest", help="Guest ID (G101) or room number (304)")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--text", help="Complaint text")
    src.add_argument("--file", help="Complaint in a .txt/.eml/.md file")
    p.add_argument("--now", default=DEMO_NOW, help=f"Current time, ISO format (default {DEMO_NOW})")
    p.add_argument("--channel", default="phone", choices=["phone", "front_desk", "email", "feedback_form"])
    p.add_argument("--resolve", metavar="TICKET_ID", help="Mark a ticket as fixed by the department")
    p.add_argument("--list", action="store_true", help="Show the complaint log")
    p.add_argument("--reset", action="store_true", help="Reset the complaint log to the seed data")
    args = p.parse_args()

    if args.reset and STATE_FILE.exists():
        STATE_FILE.unlink()
    store = TicketStore.from_file(STATE_FILE)
    now: datetime = parse_time(args.now)

    if args.reset:
        print("Complaint log reset to seed data.")
        return
    if args.list:
        print_ticket_table(store)
        return
    if args.resolve:
        if not store.get(args.resolve):
            sys.exit(f"No ticket {args.resolve}")
        store.resolve(args.resolve, now)
        print(f"{args.resolve} marked resolved at {args.now}.")
        return
    if not args.guest or not (args.text or args.file):
        p.error("--guest and one of --text/--file are required")

    result = run_complaint(read_complaint(args), args.guest, now, store, channel=args.channel)

    print(f"\nStatus: {result.status}" + (f"  ({result.error})" if result.error else ""))
    t = result.ticket
    if t:
        print("-" * 60)
        print(f"Ticket:        {t['ticket_id']}  ({t['ticket_type']})")
        print(f"Guest/room:    {t['guest_id']} / {t['room']}")
        print(f"Issue:         {t['issue_code']} -> {t['department']}")
        print(f"Severity:      {t['severity']}   due by {t['due_by']}")
        print(f"Escalate to:   {t['escalate_to']}")
        print(f"Action:        {t['action']}")
        print(f"Compensation:  {t['compensation']}")
        print(f"Draft reply:   {t['last_reply']}")
        print("-" * 60)
    else:
        print("No ticket logged.")
    if result.final_message:
        print(f"Agent: {result.final_message}")
    tot = result.totals
    print(f"\n{tot['model_calls']} model calls, {tot['tool_calls']} tool calls, {result.latency_ms} ms, "
          f"{tot['input_tokens']} in / {tot['output_tokens']} out tokens, {len(result.rejections)} policy rejections")
    print(f"Trace: {result.trace_path}")


if __name__ == "__main__":
    main()
