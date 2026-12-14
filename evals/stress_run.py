"""Two real-model probes for guards that normal runs never trigger.

    python -m evals.stress_run [--engine raw|pydantic_ai] [--model M | --model fake]

1. cost cap: a $0.002 cap on case 05. A normal run costs about $0.008, so the cap must stop it after a couple of
   model calls, with a partial report and a `budget_exceeded` event.
2. tool failure: the first call to `match_signatures` on case 03 fails. The model gets {error, hint}; the run must
   still end with a graded pass, and the trace must show the failed call and a later successful one.

These are probes, not golden cases: they change the harness (a tiny cap, an injected fault), not the logs.
"""
from __future__ import annotations

import argparse
import os
from contextlib import contextmanager

from dotenv import load_dotenv

from agent.tools import ToolBox
from evals.run_evals import CASES, ROOT, run_case
from evals.tagging import load_events

TINY_CAP_USD = 0.002
FAULT_TOOL = "match_signatures"


@contextmanager
def fail_first_call(tool: str):
    """Make the first call to `tool` return an error result, as a broken store would. Restores ToolBox.call after."""
    original, seen = ToolBox.call, {"n": 0}

    def call(self, name, arguments):
        if name == tool and seen["n"] == 0:
            seen["n"] += 1
            return {"error": f"{tool} failed: injected fault", "hint": "retry once, or use another tool"}
        return original(self, name, arguments)
    ToolBox.call = call
    try:
        yield seen
    finally:
        ToolBox.call = original


def check_cost_cap(result: dict, events: list[dict]) -> dict[str, bool]:
    return {"stopped_by_cost_cap": result.get("stop_reason") == "cost_cap",
            "budget_event_logged": any(e.get("type") == "budget_exceeded" for e in events),
            "partial_report_returned": bool(result.get("incomplete")) and bool(result.get("verdict")),
            "few_model_calls": sum(1 for e in events if e.get("type") == "model_call") <= 4}


def check_tool_failure(result: dict, events: list[dict], tool: str = FAULT_TOOL) -> dict[str, bool]:
    calls = [e for e in events if e.get("type") == "tool_call"]
    first_error = next((i for i, e in enumerate(calls) if e.get("error")), None)
    return {"failed_call_in_trace": first_error is not None,
            "model_kept_going": first_error is not None and len(calls) > first_error + 1,
            "run_submitted_a_report": result.get("stop_reason") == "submitted",
            "case_still_passes": bool(result.get("passed"))}


def run_probes(model: str, engine: str, max_steps: int = 25) -> dict[str, dict]:
    out = {}
    case5 = next(p for p in (CASES / "dev").iterdir() if p.name.startswith("05_"))
    r = run_case(case5, model, max_steps, engine, max_cost=TINY_CAP_USD)
    out["cost_cap"] = {"result": r, "checks": check_cost_cap(r, load_events(ROOT / r["trace"]) if "trace" in r else [])}
    case3 = next(p for p in (CASES / "dev").iterdir() if p.name.startswith("03_"))
    with fail_first_call(FAULT_TOOL):
        r = run_case(case3, model, max_steps, engine)
    out["tool_failure"] = {"result": r, "checks": check_tool_failure(r, load_events(ROOT / r["trace"]) if "trace" in r else [])}
    return out


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None)
    ap.add_argument("--engine", default="pydantic_ai", choices=["pydantic_ai", "raw"])
    a = ap.parse_args()
    model = a.model or os.environ.get("SHERLOG_MODEL", "anthropic/claude-haiku-5-5")
    ok = True
    for name, p in run_probes(model, a.engine).items():
        r = p["result"]
        print(f"\n{name}: engine={a.engine} model={model} steps={r.get('steps')} cost={r.get('cost_usd')} "
              f"stop={r.get('stop_reason')} incomplete={r.get('incomplete')} verdict={r.get('verdict')}")
        for k, v in p["checks"].items():
            print(f"  {'ok  ' if v else 'FAIL'} {k}")
            ok &= v
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
