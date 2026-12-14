"""Command line: ``sdlc-pipeline run --issue <url> [--workspace DIR]``."""

from __future__ import annotations

import argparse
import os
import sys

from sdlc_pipeline import __version__
from sdlc_pipeline.llm import LLMError
from sdlc_pipeline.pipeline import run_pipeline


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="sdlc-pipeline", description="Planner → engineer → tester agents for one issue."
    )
    ap.add_argument("--version", action="version", version=f"sdlc-pipeline {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="Run the pipeline on one issue")
    run.add_argument("--issue", required=True, help="Issue URL")
    run.add_argument("--workspace", default=".", help="Project folder (default: cwd)")
    run.add_argument("--max-steps", type=int, default=None, help="Step cap per agent")
    args = ap.parse_args(argv)

    os.chdir(args.workspace)
    try:
        report = run_pipeline(args.issue, max_steps=args.max_steps)
    except LLMError as exc:
        print(f"sdlc-pipeline: {exc}", file=sys.stderr)
        return 2
    for r in report.results:
        print(f"[{r.agent}] {r.stopped} after {r.steps} steps")
    print(report.verdict)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
