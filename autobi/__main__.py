"""AutoBI Assistant command line.

    python -m autobi demo                        # build the synthetic demo sources in data/demo/
    python -m autobi onboard                     # learn the sources in sources.toml, save the profile
    python -m autobi ask "Which industry brings in the most revenue?"
    python -m autobi sources                     # list connected sources (no model call)

`--config PATH` picks another workspace file (default: sources.toml).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import graph
from .demo import DEMO_DIR, build_demo
from .sources import Workspace


def main() -> None:
    parser = argparse.ArgumentParser(prog="autobi", description="AutoBI Assistant")
    parser.add_argument("--config", default="sources.toml", help="workspace file (default: sources.toml)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="build the synthetic demo sources")
    sub.add_parser("sources", help="list connected sources")
    sub.add_parser("onboard", help="explore every source and save the data profile")
    ask = sub.add_parser("ask", help="answer a question")
    ask.add_argument("question")
    args = parser.parse_args()

    if args.command == "demo":
        print(f"Built {build_demo()}")
        return
    if not (DEMO_DIR / "billing.db").exists() and "data/demo" in Path(args.config).read_text():
        build_demo()  # a fresh clone: the default workspace points at the demo sources
    ws = Workspace.from_config(args.config)
    if args.command == "sources":
        print(json.dumps(ws.list_sources(), indent=2))
        return
    trace = graph.onboard(ws) if args.command == "onboard" else graph.ask(ws, args.question)
    print(trace.answer)
    if args.command == "onboard" and ws.profile_path and ws.profile_path.exists():
        print(f"\nProfile: {ws.profile_path}")
    print("\nTrace:")
    trace.print_summary()
    print(f"  saved: traces/{trace.run_id}.json")


if __name__ == "__main__":
    main()
