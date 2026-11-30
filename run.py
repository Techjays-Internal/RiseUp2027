"""
Command line entry point.

    python run.py "What should I order this week?"
    python run.py "What is about to go to waste?" --verbose
    python run.py "What should I order this week?" --approve

With --approve the agent pauses before it saves a purchase order or a promo
and asks you, in the terminal, to approve or reject each one.
"""

import argparse
import sys

from shop_agent.agent import describe_draft, resume_agent, run_agent


def ask_in_terminal(pending: list[dict]) -> dict:
    """Ask the person at the keyboard about each proposal. Returns the
    decisions in the shape resume_agent() expects."""
    decisions = {}
    for proposal in pending:
        draft = proposal["draft"]
        print(f"\nPROPOSAL: {describe_draft(draft)}")
        print(f"  reason: {draft['reason']}")
        approve = input("  approve? [y/n] ").strip().lower().startswith("y")
        note = "" if approve else input("  note for the agent (optional): ").strip()
        decisions[proposal["id"]] = {"action": "approve" if approve else "reject", "note": note}
    return decisions


def main() -> int:
    parser = argparse.ArgumentParser(description="Shop Operations Agent")
    parser.add_argument("question", help="The manager's question, in quotes")
    parser.add_argument("--verbose", action="store_true", help="Print each step live")
    parser.add_argument("--max-steps", type=int, default=None,
                        help="Override the step limit (default: MAX_STEPS from .env, or 25)")
    parser.add_argument("--approve", action="store_true",
                        help="Pause and ask before saving each purchase order or promo")
    args = parser.parse_args()

    # Windows consoles may not be UTF-8; don't crash on a character they can't show.
    sys.stdout.reconfigure(errors="replace")

    result = run_agent(args.question, verbose=args.verbose, max_steps=args.max_steps,
                       approval=args.approve)
    # The agent can pause more than once: after a rejection it may come back
    # with a revised proposal.
    if result["status"] == "waiting_approval" and result["findings"]:
        print("\n=== Findings ===")
        print(result["findings"])
    while result["status"] == "waiting_approval":
        result = resume_agent(result["run_id"], ask_in_terminal(result["pending"]))

    print("\n=== Answer ===")
    print(result["answer"])
    print("\n=== Drafts, approved and rejected files ===")
    print("\n".join(result["drafts"]) if result["drafts"] else "(none)")
    print("\n=== Run ===")
    print(f"status: {result['status']}   steps: {result['steps']} "
          f"({result['model_calls']} model calls, {result['tool_calls']} tool calls)   "
          f"tokens: {result['tokens']}   time: {result['latency_ms'] / 1000:.1f}s")
    print(f"trace:  {result['trace_path']}")
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
