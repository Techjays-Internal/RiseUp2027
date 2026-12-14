import argparse
import sys

import psycopg
from dotenv import load_dotenv

from pepsight.agent.graph import DEFAULT_MAX_STEPS, run_agent
from pepsight.db.connection import Database
from pepsight.harness.memory import open_memory
from pepsight.llm import make_chat_model, model_config


def main() -> int:
    parser = argparse.ArgumentParser(prog="pepsight", description="Ask Pepcare data a question.")
    parser.add_argument("question", help="The question, in plain English.")
    parser.add_argument("--max-steps", type=int, default=DEFAULT_MAX_STEPS)
    parser.add_argument(
        "--thread", default="", help="Continue an earlier conversation (follow-up question)."
    )
    args = parser.parse_args()

    load_dotenv()
    config = model_config()
    try:
        with Database() as conn, open_memory() as memory:
            result = run_agent(
                args.question,
                make_chat_model(config),
                conn,
                args.max_steps,
                config.model,
                checkpointer=memory,
                thread_id=args.thread,
            )
    except psycopg.OperationalError as error:
        print(f"The database could not be reached after retries: {error}".strip())
        return 2

    trace_path = result.trace.save()
    totals = result.trace.totals
    print(result.answer)
    print(
        f"\n[{result.outcome}] {totals['model_calls']} model calls, "
        f"{totals['tool_calls']} tool calls, "
        f"{totals['input_tokens']} in / {totals['output_tokens']} out tokens, "
        f"~${totals['cost_usd']:.3f}, {totals['latency_ms'] / 1000:.1f}s"
    )
    print(f"Trace: {trace_path}")
    print(f'Follow up: python -m pepsight --thread {result.trace.thread_id} "..."')
    return 0 if result.outcome == "answered" else 1


if __name__ == "__main__":
    sys.exit(main())
