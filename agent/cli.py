"""Command line: ask one question and watch the trace.

python -m agent.cli "What will the max temperature be in Chennai tomorrow?"
python -m agent.cli "Rain in Chennai on 2026-11-20?" --as-of 2026-11-18 --engine graph
python -m agent.cli "..." --model subapi   # Claude via local subAPI (subscription, no API key)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sys

from dotenv import load_dotenv

# Named explicitly: under `python -m agent.cli` the module's __name__ is __main__.
log = logging.getLogger("agent.cli")


def main(argv: list[str] | None = None) -> int:
    """Parse the command line, run one question and print the answer as JSON.

    The trace path and any guardrail notes go to stderr.

    Args:
        argv: Command-line arguments without the program name; None reads sys.argv.

    Returns:
        The exit code: 0 when the run ended without an error, 1 otherwise.
    """
    load_dotenv()
    from agent import engine_for
    from agent.llm import make_model
    from agent.logs import setup_logging
    from agent.usage import record_if_configured

    p = argparse.ArgumentParser(description="Chennai forecast-correction agent")
    p.add_argument("question")
    p.add_argument("--engine", choices=["raw", "graph"], default="graph")
    p.add_argument(
        "--model",
        default="scripted",
        help=(
            "scripted (offline, free), or subapi or subapi/<model> "
            "(Claude through the local subAPI gateway, on the subscription)"
        ),
    )
    p.add_argument(
        "--as-of",
        type=dt.date.fromisoformat,
        default=dt.date.today().isoformat(),
        help="asking day, YYYY-MM-DD (back-test a past day)",
    )
    p.add_argument("--quiet", action="store_true", help="no live trace on stderr")
    args = p.parse_args(argv)
    setup_logging()
    try:
        model = make_model(args.model)
    except ValueError as exc:
        p.error(str(exc))

    try:
        result = engine_for(args.engine).run(args.question, args.as_of, model, echo=not args.quiet)
    except Exception as exc:
        log.exception("run failed unexpectedly")
        first_line = (str(exc).splitlines() or [type(exc).__name__])[0]
        print(f"error: {first_line} (details in the log file)", file=sys.stderr)
        return 1
    record_if_configured(result)  # LlmCall rows, only with AGENT_STORE=db; never fails the run
    print(json.dumps(result.answer, indent=2))
    if result.guardrail_notes:
        print("guardrails: " + "; ".join(result.guardrail_notes), file=sys.stderr)
    print(f"trace: {result.trace_path}", file=sys.stderr)
    return 0 if result.error is None else 1


if __name__ == "__main__":
    sys.exit(main())
