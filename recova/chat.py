"""Run one Recova call.

Interactive:   uv run python -m recova.chat --account A-1001
Scripted:      uv run python -m recova.chat --account A-1001 --say "Yes, this is Priya" --say "..."
Raw loop:      add --impl raw   (the hand-rolled loop from Tuesday)
Fault test:    add --faults get_account:raise   (or set RECOVA_FAULTS; see recova/harness.py)
"""

from __future__ import annotations

import argparse
import json

from .harness import Harness, load_prior_calls
from .tools import CallSession, load_accounts
from .trace import Trace


def make_agent(impl: str, session: CallSession, trace: Trace, harness: Harness | None = None):
    if impl == "raw":
        from .raw_loop import RawLoopAgent
        return RawLoopAgent(session, trace, harness)
    if impl == "langgraph":
        from .graph_agent import GraphAgent
        return GraphAgent(session, trace, harness)
    if impl == "adk":  # Wednesday spike, kept for the record; see spikes/README.md
        from spikes.adk_spike import AdkAgent
        return AdkAgent(session, trace)
    raise ValueError(f"Unknown impl {impl!r}; use 'langgraph' or 'raw'.")


def run_call(account_id: str, turns: list[str] | None, impl: str = "langgraph", label: str = "chat",
             verbose: bool = True, faults: str | dict | None = None, budget_usd: float | None = None,
             state_dir: str | None = None, context_budget: int | None = None) -> tuple[CallSession, Trace]:
    """Run a call. With `turns`, play them as the borrower; without, read from stdin."""
    session = CallSession.start(account_id)
    session.prior_calls = load_prior_calls(account_id, state_dir)
    trace = Trace(label, impl, verbose=verbose)
    trace.note(f"call to {session.customer_name} ({account_id}), impl={impl}")
    harness = Harness(session, trace, faults=faults, budget_usd=budget_usd, state_dir=state_dir,
                      context_budget=context_budget)
    agent = make_agent(impl, session, trace, harness)
    agent.open_call()
    queue = list(turns) if turns is not None else None
    while not session.ended:
        if queue is not None:
            if not queue:
                break
            text = queue.pop(0)
        else:
            try:
                text = input("\n  you > ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not text:
                continue
        agent.respond(text)
    harness.finish()
    trace.finish({**session.outcome(), "cost_usd": round(harness.cost_usd, 5)})
    return session, trace


def main() -> None:
    p = argparse.ArgumentParser(description="Run one Recova collections call (text simulation).")
    p.add_argument("--account", default="A-1001", choices=sorted(load_accounts()))
    p.add_argument("--impl", default="langgraph", choices=["langgraph", "raw", "adk"])
    p.add_argument("--say", action="append", help="Borrower line (repeat). Omit for interactive mode.")
    p.add_argument("--faults", default=None, help="Inject failures, e.g. 'get_account:raise,model:down'.")
    p.add_argument("--budget-usd", type=float, default=None, help="Cost cap for this call (default from .env).")
    a = p.parse_args()
    session, _ = run_call(a.account, a.say, a.impl, faults=a.faults, budget_usd=a.budget_usd)
    print("\n  outcome:", json.dumps(session.outcome(), indent=2))


if __name__ == "__main__":
    main()
