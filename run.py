"""
Command line entry point.

    python run.py "What should I order this week?"
    python run.py "What is about to go to waste?" --verbose
    python run.py "What should I order this week?" --approve

With --approve the agent pauses before it saves a purchase order or a promo
and asks you, in the terminal, to approve or reject each one.

A run that is waiting for a decision is saved on disk, so it can be answered
later, even after a restart:

    python run.py --pending              # list the runs that are waiting
    python run.py --resume <run_id>      # answer one of them
"""

import argparse
import sys

from shop_agent.agent import describe_draft, list_waiting, resume_agent, run_agent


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
    parser.add_argument("question", nargs="?", help="The manager's question, in quotes")
    parser.add_argument("--verbose", action="store_true", help="Print each step live")
    parser.add_argument("--max-steps", type=int, default=None,
                        help="Override the step limit (default: MAX_STEPS from .env, or 25)")
    parser.add_argument("--approve", action="store_true",
                        help="Pause and ask before saving each purchase order or promo")
    parser.add_argument("--max-cost", type=float, default=None,
                        help="Stop the run at this estimated cost in US dollars "
                             "(default: MAX_COST_USD from .env, or 0.75)")
    parser.add_argument("--pending", action="store_true",
                        help="List the runs that are waiting for a decision")
    parser.add_argument("--resume", metavar="RUN_ID",
                        help="Answer a run that is waiting for a decision")
    args = parser.parse_args()

    # Windows consoles may not be UTF-8; don't crash on a character they can't show.
    sys.stdout.reconfigure(errors="replace")

    if args.pending:
        waiting = list_waiting()
        for run in waiting:
            print(f"{run['run_id']}  saved {run['saved_at']} UTC  \"{run['question']}\"")
            for proposal in run["pending"]:
                print(f"    - {describe_draft(proposal['draft'])}")
        print(f"{len(waiting)} run(s) waiting for a decision.")
        return 0
    if args.resume:
        run = next((r for r in list_waiting() if r["run_id"] == args.resume), None)
        if run is None:
            print(f"No run with id '{args.resume}' is waiting. See: python run.py --pending")
            return 2
        result = {"status": "waiting_approval", "run_id": run["run_id"],
                  "findings": run["findings"], "pending": run["pending"]}
    elif args.question:
        result = run_agent(args.question, verbose=args.verbose, max_steps=args.max_steps,
                           approval=args.approve, max_cost=args.max_cost)
    else:
        parser.error("give a question, or use --pending or --resume RUN_ID")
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
          f"tokens: {result['tokens']}   est. cost: ${result['cost_usd']:.4f}   "
          f"time: {result['latency_ms'] / 1000:.1f}s")
    if result["guards"]:
        print(f"guards: {', '.join(result['guards'])}")
    print(f"trace:  {result['trace_path']}")
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
