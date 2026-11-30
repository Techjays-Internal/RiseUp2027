"""Pass/fail eval runner over the golden set.

  uv run python -m evals.run_evals --agent deep                 # full golden set
  uv run python -m evals.run_evals --agent raw --cases gs-01,gs-11
  uv run python -m evals.run_evals --agent deep --weaken no-crm  # sanity check: pass rate must drop
  uv run python -m evals.run_evals --agent deep --model claude-haiku-4-5 --workers 4

Writes evals/results/<timestamp>_<agent>_<model>[_<weaken>].json and prints a table.
Exit code 1 if the pass rate is below --fail-under (default 0).
"""

from __future__ import annotations

import argparse
import json
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from qualifier import config
from qualifier.cli import AGENTS, run_agent
from qualifier.tools import TOOL_FUNCS

from .checks import check_case, passed, signal_diff
from .graders import get_email_grader

HERE = Path(__file__).resolve().parent
WEAKENINGS = {
    "no-crm": "remove the crm_lookup tool",
    "no-crm-strict": "remove crm_lookup and search_crm, so the contact's CRM record cannot be found at all",
    "no-score": "remove the score_lead tool (the scoring code)",
    "weak-model": f"swap to WEAK_MODEL ({config.WEAK_MODEL})",
}


def load_cases(path: Path, ids: str | None) -> list[dict]:
    cases = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    if ids:
        keep = set(ids.split(","))
        cases = [c for c in cases if c["id"] in keep]
    return cases


def run_one(case: dict, agent: str, model: str, tools: dict, grader=None) -> dict:
    out = run_agent(agent, case["input"]["email"], case["input"]["message"], model, tools=tools)
    checks = check_case(case, out, grader) if grader else check_case(case, out)
    t = out["trace"]
    return {"id": case["id"], "category": case["category"], "type": case.get("type"), "hard": case.get("hard", False),
            "passed": passed(checks), "checks": checks,
            "signal_diff": signal_diff(case, out), "status": out["status"], "result": out["result"],
            "expected": case["expected"], "cost_usd": t["cost_usd"], "latency_ms": t["latency_ms"], "steps": t["steps"],
            "model_calls": t["model_calls"], "input_tokens": t["input_tokens"], "output_tokens": t["output_tokens"], "trace_file": t["trace_file"]}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--agent", choices=AGENTS, default="openai")  # the chosen build (DECISIONS.md D9)
    p.add_argument("--model", default=None)
    p.add_argument("--set", default=str(HERE / "golden_set.jsonl"))
    p.add_argument("--cases", default=None, help="comma-separated case ids")
    p.add_argument("--weaken", choices=sorted(WEAKENINGS), default=None)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--fail-under", type=float, default=0.8,
                   help="min pass rate 0-1; exit code 1 below it (default 0.8 = the Week 1 gate on the 19 cases)")
    p.add_argument("--hard-only", action="store_true", help="only cases marked hard (v2 set)")
    p.add_argument("--email-grader", default=None, help="code (default) or jev; see evals/graders.py")
    a = p.parse_args(argv)
    grader = get_email_grader(a.email_grader)

    model = a.model or config.MODEL
    tools = dict(TOOL_FUNCS)
    if a.weaken == "no-crm":
        tools.pop("crm_lookup")
    elif a.weaken == "no-crm-strict":  # no-crm leaked: search_crm also returns a lead_id (EVALS.md)
        tools.pop("crm_lookup")
        tools.pop("search_crm")
    elif a.weaken == "no-score":
        tools.pop("score_lead")
    elif a.weaken == "weak-model":
        model = config.WEAK_MODEL

    cases = load_cases(Path(a.set), a.cases)
    if a.hard_only:
        cases = [c for c in cases if c.get("hard")]
    print(f"Running {len(cases)} cases | agent={a.agent} model={model} weaken={a.weaken or '-'}")
    with ThreadPoolExecutor(max_workers=max(1, a.workers)) as pool:
        rows = list(pool.map(lambda c: run_one(c, a.agent, model, tools, grader), cases))

    check_names = sorted({k for r in rows for k in r["checks"]})
    per_check = {k: [r["checks"][k] for r in rows if r["checks"].get(k) is not None] for k in check_names}
    summary = {
        "pass_rate": round(sum(r["passed"] for r in rows) / max(1, len(rows)), 3),
        "passed": sum(r["passed"] for r in rows), "total": len(rows),
        "per_check": {k: round(sum(v) / len(v), 3) for k, v in per_check.items() if v},
        "mean_cost_usd": round(statistics.mean(r["cost_usd"] for r in rows), 5) if rows else 0,
        "mean_latency_ms": round(statistics.mean(r["latency_ms"] for r in rows), 1) if rows else 0,
        "mean_steps": round(statistics.mean(r["steps"] for r in rows), 1) if rows else 0,
        "mean_model_calls": round(statistics.mean(r["model_calls"] for r in rows), 1) if rows else 0,
        "mean_input_tokens": round(statistics.mean(r["input_tokens"] for r in rows)) if rows else 0,
        "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 4),
    }

    print(f"\n{'case':7}{'category':27}{'pass':6}{'tier':14}{'owner':20}failed checks")
    for r in rows:
        tier = (r["result"] or {}).get("tier", r["status"])
        owner = (r["result"] or {}).get("owner_id", "-")
        failed = [k for k, v in r["checks"].items() if v is False]
        print(f"{r['id']:7}{r['category']:27}{'PASS' if r['passed'] else 'FAIL':6}{tier:14}{owner:20}{','.join(failed)}")
        for d in r["signal_diff"]:
            print(f"{'':7}signal {d}")
    print(f"\nPass rate {summary['passed']}/{summary['total']} = {summary['pass_rate']:.0%}")
    print("Per check: " + ", ".join(f"{k}={v:.0%}" for k, v in summary["per_check"].items()))
    print(f"Mean cost ${summary['mean_cost_usd']} | mean latency {summary['mean_latency_ms']} ms | mean steps {summary['mean_steps']} "
          f"| mean model calls {summary['mean_model_calls']} | mean input tokens {summary['mean_input_tokens']}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    name = f"{stamp}_{a.agent}_{model.replace(':', '-')}" + (f"_{a.weaken}" if a.weaken else "") + ".json"
    out_path = HERE / "results" / name
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text(json.dumps({"config": {"agent": a.agent, "model": model, "weaken": a.weaken, "set": a.set},
                                    "summary": summary, "cases": rows}, indent=2, default=str))
    print(f"Results: {out_path.relative_to(HERE.parent)}")
    return 0 if summary["pass_rate"] >= a.fail_under else 1


if __name__ == "__main__":
    raise SystemExit(main())
