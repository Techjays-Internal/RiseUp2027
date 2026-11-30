"""Run the agent on one scenario and print the trace as it goes.

    python -m triage.run s07_bad_code_deploy
    python -m triage.run s07_bad_code_deploy --model claude/haiku --max-steps 10
    python -m triage.run --list
"""
from __future__ import annotations

import argparse
import importlib
import json
from datetime import datetime
from pathlib import Path

from . import agent_raw, llm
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
    result = AGENTS[a.agent](a.scenario, model=a.model, max_steps=a.max_steps, trace=Trace(path, echo=True))
    print("\n" + json.dumps(result["report"], indent=2) if result["report"] else f"\nNo report ({result['status']}).")
    print(f"Trace: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
