#!/usr/bin/env python3
"""The PM's approval step: nothing goes to a SteerCo until a person has read it and the checker passes.

Reruns the checker on the page; if it passes, records who approved it and when in runs/<run>/approved.json
and renders the page again with the approval shown. If it fails, prints the problems and records nothing.
The agent is not allowed to run this script (see .claude/agent-settings.json).

Usage
  python engine/approve.py runs/run-01 --audience internal --by "Jordan Pike"
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "checker"))
sys.path.insert(0, str(ROOT / "engine"))
from check_narrative import check_page  # noqa: E402
from render import render  # noqa: E402


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run")
    ap.add_argument("--audience", choices=("internal", "client"), required=True)
    ap.add_argument("--by", required=True, help="the person approving the page")
    args = ap.parse_args()
    run = Path(args.run)
    facts_doc = json.loads((run / "facts.json").read_text(encoding="utf-8"))
    page = run / f"steerco-{args.audience}.md"
    result = check_page(page, args.audience, facts_doc)
    if not result["passed"]:
        print(f"NOT APPROVED: {page.name} fails the checker with {len(result['problems'])} problem(s)")
        for p in result["problems"]:
            print(f"  problem  {p}")
        return 1
    path = run / "approved.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data[args.audience] = {"by": args.by, "at": datetime.now().strftime("%d %b %Y %H:%M"), "words": result["words"]}
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    out = render(run, args.audience, facts_doc)
    print(f"APPROVED: {page.name} by {args.by}; rendered {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
