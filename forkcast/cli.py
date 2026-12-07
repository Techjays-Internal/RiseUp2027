"""Run Forkcast from a terminal: the same tools, rules and guardrails as the live voice agent, as text.

    uv run python -m forkcast.cli "I had two boiled eggs and a slice of white toast." "Yes, log it."
    uv run python -m forkcast.cli --offline "I just drank a glass of water."

The turns run as one conversation for a throwaway user in a temporary database. With a Gemini key
(GEMINI_API_KEY in the environment or a .env file) a Gemini text model answers; without one, or
with --offline, a rule-based stand-in for the model does, and FoodData Central is served from
recorded searches, so the command works on a fresh clone with no key and no network.

Every run prints each tool call and result, the reply, and a summary line (model calls, tool
calls, tokens, cost in USD, time), and writes a per-step trace to traces/<run_id>.jsonl.
"""

import argparse
import asyncio
import os
import sys

from dotenv import load_dotenv

from forkcast.otel import configure_export
from forkcast.sandbox import FAULTS, render_turn
from forkcast.textmode import TEXT_MODEL, run_conversation
from forkcast.trace import Tracer

STAND_IN_NOTE = (
    "Note: with no Gemini key the model is a rule-based stand-in (forkcast/offline_planner.py), "
    "not a language model. The tools, store and calorie maths are the real ones."
)


def format_summary(summary: dict, trace: str) -> str:
    tokens = summary.get("tokens")
    shown_tokens = "tokens n/a" if not tokens else f"{tokens['total']} tokens"
    cost = summary.get("cost_usd")
    shown_cost = "cost unknown" if cost is None else f"cost ${cost:.4f}"
    return (
        f"Run: {summary['model_calls']} model calls · {summary['tool_calls']} tool calls · "
        f"{shown_tokens} · {shown_cost} · {summary['latency_ms'] / 1000:.2f} s · trace {trace}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m forkcast.cli", description="Run Forkcast from a terminal, as text."
    )
    parser.add_argument("turns", nargs="+", help="what you say, one argument per turn")
    parser.add_argument("--offline", action="store_true", help="use the rule-based stand-in even with a key")
    parser.add_argument("--model", default=TEXT_MODEL, help=f"Gemini text model (default {TEXT_MODEL})")
    parser.add_argument(
        "--trace", default=None, help="trace file (default traces/<run_id>.jsonl; - for stderr)"
    )
    parser.add_argument(
        "--fdc", choices=("fixtures", "live"), default=None, help="FoodData Central source (default by model)"
    )
    parser.add_argument(
        "--fault",
        choices=FAULTS,
        default=None,
        help="break a tool on purpose: FoodData Central down, timeout, malformed, empty or injection, "
        "or tool-error (the lookup itself crashes)",
    )
    args = parser.parse_args(argv)

    load_dotenv()
    exporting = configure_export()  # optional Langfuse export, off unless FORKCAST_TRACE_EXPORT=langfuse
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or None
    fdc_key = os.environ.get("FDC_API_KEY") or "DEMO_KEY"

    stand_in = args.offline or not api_key
    if not api_key:
        print("Model: offline planner (no API key)")
    elif args.offline:
        print("Model: offline planner (--offline)")
    else:
        print(f"Model: {args.model}")
    if stand_in:
        print(STAND_IN_NOTE)
    print(flush=True)

    def show(turn) -> None:
        print("\n".join(render_turn(turn)), flush=True)
        print(flush=True)

    if exporting:
        print(f"Trace export: {exporting}")
    tracer = Tracer(args.trace)
    result = asyncio.run(
        run_conversation(
            args.turns,
            offline=args.offline,
            model=args.model,
            api_key=api_key,
            tracer=tracer,
            fdc=args.fdc,
            fdc_api_key=fdc_key,
            fault=args.fault,
            on_turn=show,
        )
    )
    print(f"FoodData Central: {result.fdc}")
    print(format_summary(result.summary or {}, result.trace))
    return 0


if __name__ == "__main__":
    sys.exit(main())
