"""Pass/fail eval runner: run each case on a fresh database, grade it, print a table, write summary.json."""

import argparse
import json
import time
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path

from support_resolver.config import Settings, load_settings
from support_resolver.evals.graders import categorize, grade
from support_resolver.session import AgentFn, run_case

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
    attempt: int = 1


def load_cases(directory: Path, only: list[str] | None = None) -> list[dict]:
    cases = [json.loads(p.read_text()) for p in Path(directory).glob("*.json")]
    if only:
        cases = [c for c in cases if any(s in c["id"] for s in only)]
    return sorted(cases, key=lambda c: c["id"])


def run_evals(cases: list[dict], settings: Settings, *, agent: str | AgentFn = "langgraph",
              out_dir: Path, repeat: int = 1) -> list[CaseResult]:
    """Run every case `repeat` times, in rounds (all cases once, then again), so an interrupted run still
    has whole rounds. With repeat 1 the run id is `<out>-<case>`; otherwise `<out>-<case>-r<attempt>`."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    case_settings = replace(settings, runs_dir=out_dir)
    results: list[CaseResult] = []
    for attempt in range(1, repeat + 1):
        for case in cases:
            results.append(_run_one(case, settings, case_settings, agent, out_dir, attempt, repeat))
    return results


def _run_one(case: dict, settings: Settings, case_settings: Settings, agent: str | AgentFn, out_dir: Path,
             attempt: int, repeat: int) -> CaseResult:
    run_id = f"{out_dir.name}-{case['id']}" + (f"-r{attempt}" if repeat > 1 else "")
    start = time.perf_counter()
    try:
        run = run_case(case["ticket"], case.get("seed_overrides"), case.get("simulated_approver"),
                       case_settings, run_id, agent=agent)
        seconds = time.perf_counter() - start
        failures = grade(case, run, settings.max_steps)
    except Exception as exc:
        return CaseResult(case["id"], False, [f"crashed: {type(exc).__name__}: {exc}"], None,
                          run_id, {}, time.perf_counter() - start, attempt)
    return CaseResult(case["id"], not failures, failures, run.result.outcome, run_id,
                      dict(run.result.totals), seconds, attempt)


def _cost(totals: dict) -> float | None:
    return totals.get("cost_usd")


def _fmt_cost(cost: float | None) -> str:
    return f"${cost:.4f}" if cost is not None else "$?"


def _total_cost(results: list[CaseResult]) -> float | None:
    costs = [_cost(r.totals) for r in results]
    return None if any(c is None for c in costs) else sum(costs)


def _failures_by_category(results: list[CaseResult]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in results:
        for failure in r.failures:
            category = categorize(failure)
            counts[category] = counts.get(category, 0) + 1
    return counts


def _pass_rates(results: list[CaseResult]) -> dict[str, dict]:
    """Per case, in first-seen order: how many runs passed out of how many."""
    rates: dict[str, dict] = {}
    for r in results:
        entry = rates.setdefault(r.case_id, {"passed": 0, "runs": 0})
        entry["runs"] += 1
        entry["passed"] += r.passed
    return rates


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="run-evals", description="Run the eval cases and report pass/fail.")
    parser.add_argument("--cases", type=Path, default=CASES_DIR, help="directory of case JSON files")
    parser.add_argument("--only", action="append", help="run only cases whose id contains this (repeatable)")
    parser.add_argument("--loop", choices=["langgraph", "raw"], default="langgraph")
    parser.add_argument("--repeat", type=_positive_int, default=1,
                        help="run every case N times and report a pass rate per case (default 1)")
    args = parser.parse_args(argv)

    settings = load_settings()
    cases = load_cases(args.cases, args.only)
    if not cases:
        print("Error: no cases to run (check --cases and --only).")
        return 1
    out_dir = EVALS_OUT / f"{datetime.now():%Y%m%d-%H%M%S}"
    start = time.perf_counter()
    results = run_evals(cases, settings, agent=args.loop, out_dir=out_dir,
                        repeat=args.repeat)  # the name: "langgraph" pauses and resumes
    elapsed = time.perf_counter() - start

    for r in results:
        calls = r.totals.get("model_calls", 0)
        attempt = f"  run {r.attempt}" if args.repeat > 1 else ""
        print(f"{'PASS' if r.passed else 'FAIL'}  {r.case_id}{attempt}  {r.outcome}  {calls} calls  "
              f"{r.seconds:.1f}s  {_fmt_cost(_cost(r.totals))}")
        for failure in r.failures:
            print(f"    {failure}")
    passed = sum(r.passed for r in results)
    total_cost = _total_cost(results)
    rates = _pass_rates(results)
    all_runs = sum(e["passed"] == e["runs"] for e in rates.values())
    if args.repeat > 1:
        print(f"Pass rate by case ({args.repeat} runs each):")
        for case_id, e in rates.items():
            flag = "" if e["passed"] == e["runs"] else ("  flaky" if e["passed"] else "  always fails")
            print(f"  {e['passed']}/{e['runs']}  {case_id}{flag}")
        print(f"Cases that passed every run: {all_runs}/{len(rates)}")
    runs = f" runs ({passed / len(results):.0%})" if args.repeat > 1 else ""
    print(f"Passed {passed}/{len(results)}{runs}, total {_fmt_cost(total_cost)}, {elapsed:.1f}s")
    by_category = _failures_by_category(results)
    if by_category:
        print("Failures by category: " + ", ".join(f"{k} {v}" for k, v in by_category.items()))
    n = len(results)
    avg_cost = None if total_cost is None else total_cost / n
    avg_seconds = sum(r.seconds for r in results) / n
    avg_calls = sum(r.totals.get("model_calls", 0) for r in results) / n
    print(f"Avg per case: {_fmt_cost(avg_cost)}, {avg_seconds:.1f}s, {avg_calls:.1f} model calls")

    summary = {"loop": args.loop, "repeat": args.repeat, "passed": passed, "total": len(results),
               "pass_rate": passed / len(results), "cases_passing_every_run": all_runs,
               "per_case": rates, "total_cost_usd": total_cost,
               "seconds": round(elapsed, 1),
               "failures_by_category": by_category, "avg_cost_usd": avg_cost,
               "avg_seconds": round(avg_seconds, 1), "avg_model_calls": avg_calls, "cases": [asdict(r) for r in results]}
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
