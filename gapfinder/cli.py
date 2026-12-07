"""Command-line entry point.

    python -m gapfinder samples/northwind --out output/northwind
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import llm, pipeline, report

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gapfinder",
                                     description="Find gaps between what sales promised and what delivery can build.")
    parser.add_argument("folder", type=Path, help="folder with the SOW, sales notes and other .md/.txt inputs")
    parser.add_argument("--reality", type=Path, default=ROOT / "config" / "reality_base.json",
                        help="reality base JSON (capabilities, constraints, past issues)")
    parser.add_argument("--categories", type=Path, default=ROOT / "config" / "categories.json")
    parser.add_argument("--engine", choices=["auto", "claude", "offline", "manual"], default="auto",
                        help="auto uses Claude if ANTHROPIC_API_KEY is set, else offline rules. "
                             "manual: run the AI steps by pasting prompts into a Claude chat, no API key needed")
    parser.add_argument("--out", type=Path, default=ROOT / "output" / "latest",
                        help="output folder for report.html, report.md and result.json")
    args = parser.parse_args(argv)

    if args.engine == "claude" and not llm.available():
        parser.error("--engine claude needs ANTHROPIC_API_KEY set")

    docs = pipeline.load_documents(args.folder)
    reality = json.loads(args.reality.read_text(encoding="utf-8"))
    categories = json.loads(args.categories.read_text(encoding="utf-8"))

    try:
        result = pipeline.run(docs, categories, reality, args.engine, out_dir=args.out)
    except pipeline.ManualPending as waiting:
        print(waiting)
        return 0

    args.out.mkdir(parents=True, exist_ok=True)
    report.write_json(result, args.out / "result.json")
    report.write_markdown(result, args.out / "report.md")
    report.write_html(result, args.out / "report.html", categories)

    t = result["totals"]
    print(f"Engine: {result['engine']}")
    print(f"Commitments: {t['commitments']} | high risk: {t['high_risk']} | "
          f"needs review: {t['needs_review']} | readiness: {result['readiness_pct']}%")
    print(f"Report: {args.out / 'report.html'}")
    return 0
