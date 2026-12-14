"""cra — Change Request Agent CLI.

  cra record data/calls/call-2026-12-03.md [--yes|--no] [--as NAME] [--engine raw|fw|adk]
  cra ask "why is the onboarding title 'Start your journey'?" [--engine raw|fw|adk]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .config import load_settings
from .prompts import ASK_SYSTEM, RECORD_SYSTEM, record_user
from .tools import Toolbox, always_no, always_yes, cli_confirmer
from .trace import Tracer


def run(engine: str, system: str, user: str, toolbox, tracer, settings) -> str:
    if engine == "fw":
        from .fw_loop import run_fw
        return run_fw(system, user, toolbox, tracer, settings)
    if engine == "adk":  # Week 2 spike; needs `uv sync --extra adk`
        from .adk_loop import run_adk
        return run_adk(system, user, toolbox, tracer, settings)
    from raw_loop.loop import run_raw
    return run_raw(system, user, toolbox, tracer, settings)


def call_meta(path: Path) -> tuple[str, str]:
    m = re.search(r"\d{4}-\d{2}-\d{2}", path.stem)
    return path.stem, (m.group(0) if m else "")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cra", description="Change Request Agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record", help="extract change requests from call notes and apply them with confirmation")
    r.add_argument("notes", type=Path)
    g = r.add_mutually_exclusive_group()
    g.add_argument("--yes", action="store_true", help="auto-confirm every proposal (demos/evals)")
    g.add_argument("--no", action="store_true", help="decline every proposal (dry run; recorded as rejected)")
    r.add_argument("--as", dest="who", default="developer", help="who is applying changes")
    a = sub.add_parser("ask", help="answer 'why is this text like this?' from the decision log")
    a.add_argument("question")
    for p in (r, a):
        p.add_argument("--engine", choices=["raw", "fw", "adk"], default="fw")
    args = ap.parse_args(argv)
    s = load_settings()

    if args.cmd == "record":
        notes = args.notes.read_text(encoding="utf-8")
        call_id, call_date = call_meta(args.notes)
        confirmer = always_yes if args.yes else always_no if args.no else cli_confirmer
        tb = Toolbox(s, notes_text=notes, call_id=call_id, call_date=call_date, confirmer=confirmer,
                     applied_by=args.who)
        tracer = Tracer("record")
        out = run(args.engine, RECORD_SYSTEM, record_user(notes, call_id), tb, tracer, s)
    else:
        tb = Toolbox(s, read_only=True)
        tracer = Tracer("ask")
        out = run(args.engine, ASK_SYSTEM, args.question, tb, tracer, s)

    print(out)
    summary = json.loads(tracer.path.read_text().splitlines()[-1])
    print(f"\n[trace] {summary['trace']}  model_calls={summary['model_calls']} tool_calls={summary['tool_calls']} "
          f"tokens={summary['prompt_tokens']}+{summary['completion_tokens']} latency={summary['total_latency_s']}s "
          f"cost=${summary.get('cost_usd', 0):.4f} (API-equivalent) retries={summary.get('retries', 0)}",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
