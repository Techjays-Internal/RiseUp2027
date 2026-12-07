"""Command-line entry point:  uv run research "your research question"

Options:
  --raw     use the hand-written loop (raw_loop.py) instead of the LangGraph agent
  --yes     save the report without asking (otherwise you are asked before it is written)
"""

import argparse
import sys


def main() -> None:
    # Windows terminals default to an old encoding; make sure web text prints.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="research", description="Web Research & Synthesis Agent")
    parser.add_argument("question", nargs="+", help="the research question")
    parser.add_argument("--raw", action="store_true", help="use the hand-written loop instead of LangGraph")
    parser.add_argument("--yes", "-y", action="store_true", help="save the report without asking")
    args = parser.parse_args()
    question = " ".join(args.question)

    if args.raw:
        from research_agent.raw_loop import run_agent
        summary = run_agent(question)
    else:
        from research_agent.graph_agent import run_research
        summary = run_research(question, confirm=None if args.yes else ask_before_saving)

    sys.exit(0 if summary.get("report_path") else 1)


def ask_before_saving(title: str, markdown: str, sources: list[dict]) -> bool:
    """Human-in-the-loop guard for the agent's only WRITE action."""
    print("\n" + "-" * 70 + f"\nThe agent wants to save this report:\n\n# {title}\n")
    print(markdown[:1500] + (" ...[preview cut]" if len(markdown) > 1500 else ""))
    print(f"\nSources: {len(sources)}")
    for s in sources:
        print(f"  [{s['id']}] {s['url']}")
    try:
        answer = input("\nSave it to outputs/? [y/N] ")
    except EOFError:  # no keyboard (piped input): never write without a yes
        print("(no input available - not saving; use --yes to save without asking)")
        return False
    return answer.strip().lower() in ("y", "yes")


if __name__ == "__main__":
    main()
