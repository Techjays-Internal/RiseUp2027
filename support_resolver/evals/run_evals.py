"""Pass/fail eval runner: run each case on a fresh database, grade it, print a table, write summary.json."""

import argparse
import json
import time
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path

from support_resolver.config import Settings, load_settings
from support_resolver.evals.graders import grade
from support_resolver.session import AGENTS, AgentFn, run_case

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_DIR = REPO_ROOT / "evals" / "cases"
EVALS_OUT = REPO_ROOT / "runs" / "evals"


@dataclass
class CaseResult:
    case_id: str
    passed: bool
    failures: list[str]
    outcome: str | None
    run_id: str
    totals: dict = field(default_factory=dict)
    seconds: float = 0.0


def load_cases(directory: Path, only: list[str] | None = None) -> list[dict]:
    cases = [json.loads(p.read_text()) for p in Path(directory).glob("*.json")]
    if only:
        cases = [c for c in cases if any(s in c["id"] for s in only)]
    return sorted(cases, key=lambda c: c["id"])


def run_evals(cases: list[dict], settings: Settings, *, agent: str | AgentFn = "langgraph",
              out_dir: Path) -> list[CaseResult]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    case_settings = replace(settings, runs_dir=out_dir)
    results: list[CaseResult] = []
    for case in cases:
        run_id = f"{out_dir.name}-{case['id']}"
        start = time.perf_counter()
        try:
            run = run_case(case["ticket"], case.get("seed_overrides"), case.get("simulated_approver"),
                           case_settings, run_id, agent=agent)
            seconds = time.perf_counter() - start
            failures = grade(case, run, settings.max_steps)
        except Exception as exc:
            results.append(CaseResult(case["id"], False, [f"crashed: {type(exc).__name__}: {exc}"], None,
                                      run_id, {}, time.perf_counter() - start))
            continue
        results.append(CaseResult(case["id"], not failures, failures, run.result.outcome, run_id,
                                  dict(run.result.totals), seconds))
    return results


def _cost(totals: dict) -> float | None:
    return totals.get("cost_usd")


def _fmt_cost(cost: float | None) -> str:
    return f"${cost:.4f}" if cost is not None else "$?"


def _total_cost(results: list[CaseResult]) -> float | None:
    costs = [_cost(r.totals) for r in results]
    return None if any(c is None for c in costs) else sum(costs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="run-evals", description="Run the eval cases and report pass/fail.")
    parser.add_argument("--cases", type=Path, default=CASES_DIR, help="directory of case JSON files")
    parser.add_argument("--only", action="append", help="run only cases whose id contains this (repeatable)")
    parser.add_argument("--loop", choices=["langgraph", "raw"], default="langgraph")
    args = parser.parse_args(argv)

    settings = load_settings()
    cases = load_cases(args.cases, args.only)
    if not cases:
        print("Error: no cases to run (check --cases and --only).")
        return 1
    out_dir = EVALS_OUT / f"{datetime.now():%Y%m%d-%H%M%S}"
    start = time.perf_counter()
    results = run_evals(cases, settings, agent=AGENTS[args.loop], out_dir=out_dir)
    elapsed = time.perf_counter() - start

    for r in results:
        calls = r.totals.get("model_calls", 0)
        print(f"{'PASS' if r.passed else 'FAIL'}  {r.case_id}  {r.outcome}  {calls} calls  "
              f"{r.seconds:.1f}s  {_fmt_cost(_cost(r.totals))}")
        for failure in r.failures:
            print(f"    {failure}")
    passed = sum(r.passed for r in results)
    total_cost = _total_cost(results)
    print(f"Passed {passed}/{len(results)}, total {_fmt_cost(total_cost)}, {elapsed:.1f}s")

    summary = {"loop": args.loop, "passed": passed, "total": len(results), "total_cost_usd": total_cost,
               "seconds": round(elapsed, 1), "cases": [asdict(r) for r in results]}
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
