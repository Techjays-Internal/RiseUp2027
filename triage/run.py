"""Run the agent on one scenario and print the trace as it goes.

    python -m triage.run s07_bad_code_deploy
    python -m triage.run s07_bad_code_deploy --model claude/haiku --max-steps 10
    python -m triage.run --list
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

from . import agent_raw, llm
from .harness import record_decision
from .trace import Trace
from .world import ROOT, scenario_ids


def _lazy(module: str):
    """Import a framework agent only when it runs, so a missing framework can't break --agent raw."""
    def run(*args, **kwargs):
        return importlib.import_module(f".{module}", __package__).run(*args, **kwargs)
    return run


AGENTS = {
    "raw": agent_raw.run,
    "langgraph": _lazy("agent_langgraph"),
    "pydantic": _lazy("agent_pydantic"),
}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("scenario", nargs="?")
    p.add_argument("--agent", default="raw", choices=AGENTS)
    p.add_argument("--model", default=llm.DEFAULT_MODEL)
    p.add_argument("--max-steps", type=int, default=15)
    p.add_argument("--list", action="store_true", help="list scenarios")
    a = p.parse_args()
    if a.list or not a.scenario:
        print("\n".join(scenario_ids()))
        return
    llm.check_gateway()
    path = ROOT / "runs" / "single" / f"{datetime.now():%Y%m%d-%H%M%S}-{a.scenario}.jsonl"
    trace = Trace(path, echo=True)
    result = AGENTS[a.agent](a.scenario, model=a.model, max_steps=a.max_steps, trace=trace)
    print("\n" + json.dumps(result["report"], indent=2) if result["report"] else f"\nNo report ({result['status']}).")
    review_proposals(result.get("proposals") or [], trace)
    t = result["totals"]
    print(f"\n{t['model_calls']} model calls, {t['prompt_tokens'] + t['completion_tokens']:,} tokens, "
          f"~${t.get('cost_usd', 0):.4f} estimated API cost, {t.get('retries', 0)} retries")
    print(f"Trace: {path.relative_to(ROOT)}")


def review_proposals(proposals: list[dict], trace: Trace, ask=input, interactive: bool | None = None) -> None:
    """Human in the loop: the agent can only propose write actions; a person decides here.

    Approval only prints what would run, because the world is synthetic. Without a terminal
    (evals, CI) proposals stay pending_approval.
    """
    pending = [p for p in proposals if p["status"] == "pending_approval"]
    if not pending:
        return
    print(f"\n{len(pending)} proposed action(s) need a human decision:")
    for p in pending:
        print(f"  {p['action']}({json.dumps(p['args'])}) because: {p['reason']}")
        if not (sys.stdin.isatty() if interactive is None else interactive):
            print("  -> left pending (no terminal to ask)")
            continue
        approved = ask("  Approve? [y/N] ").strip().lower() in ("y", "yes")
        record_decision(trace, p, approved)
        print(f"  -> would run: {p['action']} {json.dumps(p['args'])}" if approved else "  -> denied")


if __name__ == "__main__":
    main()
