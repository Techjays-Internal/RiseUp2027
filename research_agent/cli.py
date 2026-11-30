"""Command-line entry point:  uv run research "your research question"

Options:
  --raw     use the hand-written loop (raw_loop.py) instead of the LangGraph agent
"""

import argparse
import sys


def main() -> None:
    # Windows terminals default to an old encoding; make sure web text prints.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="research", description="Web Research & Synthesis Agent")
    parser.add_argument("question", nargs="+", help="the research question")
    parser.add_argument("--raw", action="store_true", help="use the hand-written loop instead of LangGraph")
    args = parser.parse_args()
    question = " ".join(args.question)

    if args.raw:
        from research_agent.raw_loop import run_agent
        summary = run_agent(question)
    else:
        from research_agent.graph_agent import run_research
        summary = run_research(question)

    sys.exit(0 if summary.get("report_path") else 1)


if __name__ == "__main__":
    main()
