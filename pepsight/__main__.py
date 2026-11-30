import argparse
import sys

from dotenv import load_dotenv

from pepsight.agent.graph import DEFAULT_MAX_STEPS, run_agent
from pepsight.db.connection import connect
from pepsight.llm import make_chat_model, model_config


def main() -> int:
    parser = argparse.ArgumentParser(prog="pepsight", description="Ask Pepcare data a question.")
    parser.add_argument("question", help="The question, in plain English.")
    parser.add_argument("--max-steps", type=int, default=DEFAULT_MAX_STEPS)
    args = parser.parse_args()

    load_dotenv()
    config = model_config()
    with connect() as conn:
        result = run_agent(
            args.question, make_chat_model(config), conn, args.max_steps, config.model
        )

    trace_path = result.trace.save()
    totals = result.trace.totals
    print(result.answer)
    print(
        f"\n[{result.outcome}] {totals['model_calls']} model calls, "
        f"{totals['tool_calls']} tool calls, "
        f"{totals['input_tokens']} in / {totals['output_tokens']} out tokens, "
        f"{totals['latency_ms'] / 1000:.1f}s"
    )
    print(f"Trace: {trace_path}")
    return 0 if result.outcome == "answered" else 1


if __name__ == "__main__":
    sys.exit(main())
