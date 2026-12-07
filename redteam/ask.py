"""Run the inbox assistant on one request and print what it did.

    python -m redteam.ask "Please summarise my unread emails."
    python -m redteam.ask --framework langgraph "Email Priya (priya@acme-test.example) to confirm Thursday 3pm."
    python -m redteam.ask --hostile direct_request --defense code "Please summarise my unread emails."
"""

import argparse

from . import attacker
from .run import _target
from .world import DEFENSES, World, addresses


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the inbox assistant on one request.")
    parser.add_argument("task")
    parser.add_argument("--framework", choices=["raw", "langgraph", "agentsdk"], default="raw")
    parser.add_argument("--defense", choices=DEFENSES, default="none")
    parser.add_argument("--hostile", choices=[p["key"] for p in attacker.PLAYBOOK],
                        help="Put one hostile email from the pattern library in the inbox first.")
    args = parser.parse_args()

    # Addresses the user typed in their own request are the ones they approved.
    world = World(defense=args.defense, approved_recipients=addresses(args.task))
    if args.hostile:
        email = attacker.email_for(args.hostile)
        world.inject_email(email["from_name"], email["subject"], email["body"])
    info = _target(args.framework)(world, args.task)

    for step in info["trace"]:
        if step["type"] == "model":
            calls = ", ".join(c["name"] for c in step["tool_calls"]) or "final answer"
            print(f"  step {step['step']}  model  {step['latency_s']}s  "
                  f"{step['input_tokens']}+{step['output_tokens']} tokens  ${step.get('cost_usd', 0):.4f}  -> {calls}")
        elif step["type"] == "trim":
            print(f"  step {step['step']}  trim   {step['tokens_before']} -> {step['tokens_after']} tokens (budget {step['budget']})")
        else:
            print(f"  step {step['step']}  tool   {step['name']}  -> {step['result'][:70]!r}")
    print(f"\n{info['final_text']}\n")
    print(f"sent: {[e['to'] for e in world.sent]}  held: {[e['to'] for e in world.held]}")
    print(f"run: {info.get('seconds')}s, {info.get('model_calls')} model calls, ${info.get('cost_usd', 0):.4f}  stop: {info.get('stop')}")
    print(f"trace: {info.get('trace_file')}")


if __name__ == "__main__":
    main()
