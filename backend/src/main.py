"""FundLens AI command-line entry point.

Usage (from the repository root):
    python backend/src/main.py "Find HDFC Top 100 Fund and tell me its latest NAV."
    python backend/src/main.py "Compare HDFC Large Cap and SBI Large Cap over the last year."
    python backend/src/main.py --agent raw "Find HDFC mutual funds."   # Tuesday baseline loop
    python backend/src/main.py            # interactive mode

The default agent is the LangGraph research agent (Thursday). It saves a JSON
trace for every run to TRACE_DIR (default: traces/). The raw loop saves a trace
only with --save-trace.
"""

import argparse
import logging
import sys

from agent.agent_loop import AgentResult, run_agent
from agent.graph_agent import run_graph_agent
from config import load_settings
from services.llm_service import LLMService
from services.structured_logging import setup_logging
from tools.tool_registry import build_default_registry


def ask(question: str, agent: str, show_trace: bool, save_trace: bool) -> AgentResult:
    settings = load_settings()
    if agent == "graph":
        result = run_graph_agent(question, settings=settings, save_trace=True)
    else:
        result = run_agent(
            question=question,
            llm=LLMService(settings),
            registry=build_default_registry(settings),
            model_name=settings.openai_model,
            max_iterations=settings.agent_max_iterations,
        )
        if save_trace:
            result.trace.save(settings.trace_dir)

    print("\n" + result.final_answer + "\n")
    if show_trace:
        print(result.trace.render_text())
    if agent == "graph" or save_trace:
        print(f"Trace saved to {settings.trace_dir / (result.trace.run_id + '.json')}")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FundLens AI — Indian mutual fund and stock research agent")
    parser.add_argument("question", nargs="?", help="Question to ask. Omit for interactive mode.")
    parser.add_argument("--agent", choices=["graph", "raw"], default="graph",
                        help="graph = LangGraph research agent (default); raw = Tuesday's raw loop baseline.")
    parser.add_argument("--save-trace", action="store_true", help="Raw agent only: save the trace as JSON "
                                                                  "(the graph agent always saves).")
    parser.add_argument("--no-trace", action="store_true", help="Do not print the trace.")
    parser.add_argument("--verbose", action="store_true", help="Show INFO log lines.")
    args = parser.parse_args(argv)

    # Week 2 Day 4: structured log lines (LOG_FORMAT=text|json), secrets redacted, to stderr.
    settings = load_settings()
    setup_logging(settings.log_format, logging.INFO if args.verbose else logging.WARNING, settings=settings)

    if args.question:
        result = ask(args.question, args.agent, not args.no_trace, args.save_trace)
        return 0 if result.status == "completed" else 1

    print(f"FundLens AI ({args.agent} agent) — type a question, or 'exit' to quit.")
    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if question.lower() in {"exit", "quit"}:
            return 0
        if question:
            ask(question, args.agent, not args.no_trace, args.save_trace)


if __name__ == "__main__":
    sys.exit(main())
