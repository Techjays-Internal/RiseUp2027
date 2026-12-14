"""Pass/fail eval runner: run each case on a fresh database, grade it, print a table, write summary.json."""

import argparse
import json
import subprocess
import time
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path

from support_resolver.config import Settings, load_settings
from support_resolver.evals.graders import DIMENSIONS, categorize, dimension_of, grade
from support_resolver.evals.judge import CRITERIA, RUBRIC_VERSION, build_input, judge_reply
from support_resolver.evals.transcript import tool_calls
from support_resolver.session import AGENTS, AgentFn, CaseRun, run_case
from support_resolver.tools.registry import ACT_TOOLS, REGISTRY
from support_resolver.trace.pricing import PRICES, cost_usd

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_DIR = REPO_ROOT / "evals" / "cases"
EVALS_OUT = REPO_ROOT / "runs" / "evals"
ROUTES_FILE = REPO_ROOT / "evals" / "routes.json"  # case id -> the specialists the ticket needs (multi loop)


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
    category: str = ""
    split: str = ""
    dimensions: dict[str, bool | None] = field(default_factory=dict)
    judge: dict | None = None  # the judge's verdicts; None when not judged
    judge_error: str | None = None  # why the judge gave no verdicts (the run counts as not judged)
    judge_cost_usd: float | None = None  # kept apart from totals: never part of the agent's cost
    not_judged_no_reply: bool = False  # the judge was on but the run had no reply to judge
    # The run ended paused for review: its reply is the harness holding message (harness/pause.py), not the
    # model's, so there is nothing of the agent's to judge.
    not_judged_holding_reply: bool = False
    route: list[str] | None = None  # specialists a multi-agent run went through (["fallback"] after a fallback)
    router_fallback: bool = False  # the multi-agent router fell back to the all-tools agent


def dimensions_for(failures: list[str], judged: bool | None) -> dict[str, bool | None]:
    """Pass/fail per quality dimension. Reply quality is `judged` (None when not judged) unless a judge
    failure says otherwise; every other dimension fails when any failure maps to it."""
    failed = {dimension_of(categorize(f)) for f in failures}
    dims: dict[str, bool | None] = {d: d not in failed for d in DIMENSIONS}
    if "reply_quality" not in failed:
        dims["reply_quality"] = judged
    return dims


def load_cases(directory: Path, only: list[str] | None = None, split: str = "dev") -> list[dict]:
    cases = [json.loads(p.read_text()) for p in Path(directory).glob("*.json")]
    if split != "all":
        cases = [c for c in cases if c.get("split", "dev") == split]
    if only:
        cases = [c for c in cases if any(s in c["id"] for s in only)]
    return sorted(cases, key=lambda c: c["id"])


def run_evals(cases: list[dict], settings: Settings, *, agent: str | AgentFn = "langgraph",
              out_dir: Path, repeat: int = 1, judge: bool = True) -> list[CaseResult]:
    """Run every case `repeat` times, in rounds (all cases once, then again), so an interrupted run still
    has whole rounds. With repeat 1 the run id is `<out>-<case>`; otherwise `<out>-<case>-r<attempt>`.
    With `judge`, every run that produced a reply is graded for reply quality too."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    case_settings = replace(settings, runs_dir=out_dir)
    results: list[CaseResult] = []
    for attempt in range(1, repeat + 1):
        for case in cases:
            results.append(_run_one(case, settings, case_settings, agent, out_dir, attempt, repeat, judge))
    return results


def _judge(case: dict, run: CaseRun, settings: Settings) -> tuple[list[str], bool | None, dict]:
    """Judge the run's reply: the judge failures, `judged` for dimensions_for, and the CaseResult fields.
    Any exception on the way (reading the trace, building the input, the client) becomes a judge error for
    this run, never a crash of the case."""
    try:
        result = judge_reply(build_input(case, tool_calls(run.trace_paths), run.result.actions,
                                         run.result.reply or ""), settings)
    except Exception as exc:  # noqa: BLE001 - reported as judge_error, the case is graded on the rest
        return [], None, {"judge": None, "judge_error": f"judge crashed: {type(exc).__name__}: {exc}",
                          "judge_cost_usd": cost_usd(settings.judge_model, 0, 0)}  # 0.0 unless unpriced
    fields = {"judge": result.verdicts, "judge_error": result.error, "judge_cost_usd": result.cost_usd}
    if result.verdicts is None:
        return [], None, fields
    failures = [f"judge {c}: {result.verdicts[c]['reason']}" for c in CRITERIA if not result.verdicts[c]["pass"]]
    return failures, True, fields


def _run_one(case: dict, settings: Settings, case_settings: Settings, agent: str | AgentFn, out_dir: Path,
             attempt: int, repeat: int, judge: bool = True) -> CaseResult:
    run_id = f"{out_dir.name}-{case['id']}" + (f"-r{attempt}" if repeat > 1 else "")
    start = time.perf_counter()
    try:
        run = run_case(case["ticket"], case.get("seed_overrides"), case.get("simulated_approver"),
                       case_settings, run_id, agent=agent)
        seconds = time.perf_counter() - start
        failures = grade(case, run, settings.max_steps)
        judged, judge_fields = None, {}
        if judge and run.result.reply and run.result.stop_reason != "paused":
            judge_failures, judged, judge_fields = _judge(case, run, settings)
            failures += judge_failures
        elif judge and run.result.reply:
            judge_fields = {"not_judged_holding_reply": True}
        elif judge:
            judge_fields = {"not_judged_no_reply": True}
    except Exception as exc:
        failures = [f"crashed: {type(exc).__name__}: {exc}"]
        return CaseResult(case["id"], False, failures, None, run_id, {}, time.perf_counter() - start, attempt,
                          case.get("category", ""), case.get("split", "dev"), dimensions_for(failures, None))
    route = run.result.route  # a resumed run keeps the first segment's route
    return CaseResult(case["id"], not failures, failures, run.result.outcome, run_id,
                      dict(run.result.totals), seconds, attempt, case.get("category", ""),
                      case.get("split", "dev"), dimensions_for(failures, judged), **judge_fields,
                      route=list(route) if route is not None else None,
                      router_fallback=route == ["fallback"])


def _cost(totals: dict) -> float | None:
    return totals.get("cost_usd")


def _fmt_cost(cost: float | None) -> str:
    return f"${cost:.4f}" if cost is not None else "$?"


def _total_cost(results: list[CaseResult]) -> float | None:
    costs = [_cost(r.totals) for r in results]
    return None if any(c is None for c in costs) else sum(costs)


def _judge_cost(results: list[CaseResult]) -> float | None:
    """Total judge cost over the judged runs (None when nothing was judged or a price is unknown)."""
    judged = [r for r in results if r.judge is not None or r.judge_error is not None]
    if not judged or any(r.judge_cost_usd is None for r in judged):
        return None
    return round(sum(r.judge_cost_usd for r in judged), 6)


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


def _per_category(results: list[CaseResult]) -> dict[str, dict]:
    """Per case category, sorted by name: runs passed out of runs, and what those runs cost."""
    by_cat: dict[str, dict] = {}
    for r in results:
        entry = by_cat.setdefault(r.category or "uncategorized", {"passed": 0, "runs": 0, "cost_usd": 0.0})
        entry["runs"] += 1
        entry["passed"] += r.passed
        cost = _cost(r.totals)
        entry["cost_usd"] = None if cost is None or entry["cost_usd"] is None else entry["cost_usd"] + cost
    for entry in by_cat.values():
        entry["pass_rate"] = entry["passed"] / entry["runs"]
        if entry["cost_usd"] is not None:
            entry["cost_usd"] = round(entry["cost_usd"], 6)
    return dict(sorted(by_cat.items()))


def _per_dimension(results: list[CaseResult]) -> dict[str, dict]:
    """Per quality dimension: runs passed out of runs where it was measured (None = not measured)."""
    out: dict[str, dict] = {}
    for dim in DIMENSIONS:
        values = [r.dimensions[dim] for r in results if r.dimensions.get(dim) is not None]
        passed = sum(values)
        out[dim] = {"passed": passed, "measured": len(values),
                    "pass_rate": passed / len(values) if values else None}
    return out


def _spread(rates: list[float]) -> dict:
    return {"rounds": rates, "mean": sum(rates) / len(rates), "min": min(rates), "max": max(rates)}


def _rounds(results: list[CaseResult], repeat: int) -> tuple[dict, dict]:
    """Pass rate per round (attempt) overall and per dimension, with mean/min/max across rounds."""
    overall: list[float] = []
    per_dim: dict[str, list[float]] = {d: [] for d in DIMENSIONS}
    for attempt in range(1, repeat + 1):
        rnd = [r for r in results if r.attempt == attempt]
        overall.append(sum(r.passed for r in rnd) / len(rnd))
        for dim, e in _per_dimension(rnd).items():
            if e["pass_rate"] is not None:
                per_dim[dim].append(e["pass_rate"])
    return _spread(overall), {d: _spread(v) for d, v in per_dim.items() if v}


SINGLE_ROUND_BAND = 0.05


def _rate(summary: dict, dim: str | None) -> tuple[float | None, float]:
    """A summary's pass rate (overall or for one dimension) and its band (min-to-max spread across rounds)."""
    rounds = summary.get("overall_rounds") if dim is None else (summary.get("per_dimension_rounds") or {}).get(dim)
    if rounds and rounds.get("mean") is not None:
        return rounds["mean"], rounds["max"] - rounds["min"]
    if dim is None:
        return summary.get("pass_rate"), SINGLE_ROUND_BAND
    return ((summary.get("per_dimension") or {}).get(dim) or {}).get("pass_rate"), SINGLE_ROUND_BAND


def compare(current: dict, baseline: dict) -> dict:
    """Regression verdict: a rate regressed when it fell below the baseline by more than the baseline's band."""
    notes: list[str] = []
    entries: dict[str, dict] = {}
    for name, dim in [("overall", None)] + [(d, d) for d in DIMENSIONS]:
        cur, _ = _rate(current, dim)
        base, band = _rate(baseline, dim)
        if cur is None or base is None:
            if dim is not None and (cur is not None or base is not None):
                side = "baseline" if base is None else "current run"
                notes.append(f"{dim}: not compared ({side} has no measured rate)")
            continue
        entries[name] = {"baseline": base, "current": cur, "delta": round(cur - base, 4), "band": band,
                         "regressed": cur < base - band - 1e-9}
    overall = entries.pop("overall", None)
    if overall is None:
        notes.append("overall: not compared (no pass rate on one side)")
        overall = {"baseline": None, "current": None, "delta": None, "band": SINGLE_ROUND_BAND, "regressed": False}
    return {"overall": overall, "dimensions": entries, "notes": notes,
            "regressed": overall["regressed"] or any(e["regressed"] for e in entries.values())}


def _print_comparison(result: dict) -> None:
    for name, e in [("overall", result["overall"]), *result["dimensions"].items()]:
        if e["baseline"] is None:
            continue
        print(f"{name:<18}{e['baseline']:.2f} -> {e['current']:.2f}  ({e['delta']:+.2f}, band {e['band']:.2f})"
              + ("  REGRESSION" if e["regressed"] else ""))
    for note in result["notes"]:
        print(f"Note: {note}")
    print("Verdict: " + ("REGRESSION against the baseline" if result["regressed"] else "no regression"))


def _git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True,
                             text=True, timeout=10, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return out or "unknown"


def step_type(tool_names: list[str]) -> str:
    """What a model call was for, judged by the tools it asked for."""
    if not tool_names:
        return "no_tool_call"
    if any(n in ACT_TOOLS for n in tool_names):
        return "act"
    if "send_reply" in tool_names:
        return "reply"
    return "lookup"


def _cost_breakdown(results: list[CaseResult], model: str, out_dir: Path) -> dict:
    """Where the money goes: input vs output tokens (from run totals, at list price) and model-call
    cost by step type (from the traces in out_dir, resumed segments included)."""
    pt = sum(r.totals.get("prompt_tokens", 0) for r in results)
    ct = sum(r.totals.get("completion_tokens", 0) for r in results)
    price = PRICES.get(model)
    by_step: dict[str, dict] = {k: {"model_calls": 0, "cost_usd": 0.0}
                                for k in ("lookup", "act", "reply", "no_tool_call")}
    for path in sorted(Path(out_dir).glob("*.jsonl")):
        for line in path.read_text().splitlines():
            e = json.loads(line)
            if e.get("type") != "model_call":
                continue
            entry = by_step[step_type([c.get("name") for c in e.get("tool_calls") or []])]
            entry["model_calls"] += 1
            cost = e.get("cost_usd")
            if cost is None or entry["cost_usd"] is None:
                entry["cost_usd"] = None
            else:
                entry["cost_usd"] = round(entry["cost_usd"] + cost, 6)
    return {"input_tokens": pt, "output_tokens": ct,
            "input_cost_usd": round(pt * price[0] / 1e6, 6) if price else None,
            "output_cost_usd": round(ct * price[1] / 1e6, 6) if price else None,
            "by_step": {k: v for k, v in by_step.items() if v["model_calls"]}}


def _cost_by_agent(out_dir: Path) -> dict[str, dict]:
    """Model calls and their cost per agent of a multi-agent run (router, each specialist, fallback), from
    the `agent` field of the model_call events in out_dir's traces, resumed segments included."""
    by_agent: dict[str, dict] = {}
    for path in sorted(Path(out_dir).glob("*.jsonl")):
        for line in path.read_text().splitlines():
            e = json.loads(line)
            if e.get("type") != "model_call":
                continue
            entry = by_agent.setdefault(e.get("agent") or "unknown", {"model_calls": 0, "cost_usd": 0.0})
            entry["model_calls"] += 1
            cost = e.get("cost_usd")
            if cost is None or entry["cost_usd"] is None:
                entry["cost_usd"] = None
            else:
                entry["cost_usd"] = round(entry["cost_usd"] + cost, 6)
    return dict(sorted(by_agent.items()))


def _router_accuracy(results: list[CaseResult], routes: dict[str, list[str]]) -> dict:
    """How often the router picked every specialist the case needs (routes.json). A route is correct when it
    includes all of them; with_extra counts correct routes that named more; a fallback is incorrect. Cases
    missing from routes.json are not counted."""
    correct = total = with_extra = 0
    for r in results:
        needed = routes.get(r.case_id)
        if not needed:
            continue
        total += 1
        if r.router_fallback or r.route is None or not set(needed) <= set(r.route):
            continue
        correct += 1
        with_extra += len(set(r.route)) > len(set(needed))
    return {"correct": correct, "total": total, "with_extra": with_extra}


def _multi_fields(results: list[CaseResult], out_dir: Path) -> dict:
    """Summary fields only a multi-agent run has."""
    routes = json.loads(ROUTES_FILE.read_text()) if ROUTES_FILE.exists() else {}
    return {"cost_by_agent": _cost_by_agent(out_dir),
            "router_fallbacks": sum(r.router_fallback for r in results),
            "pass_rate_fallback_as_fail": sum(r.passed and not r.router_fallback for r in results) / len(results),
            "router_accuracy": _router_accuracy(results, routes)}


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="run-evals", description="Run the eval cases and report pass/fail.")
    parser.add_argument("--cases", type=Path, default=CASES_DIR, help="directory of case JSON files")
    parser.add_argument("--only", action="append", help="run only cases whose id contains this (repeatable)")
    parser.add_argument("--loop", choices=sorted(AGENTS), default="langgraph")
    parser.add_argument("--repeat", type=_positive_int, default=1,
                        help="run every case N times and report a pass rate per case (default 1)")
    parser.add_argument("--split", choices=["dev", "held_out", "all"], default="dev",
                        help="which cases to run (default dev; held_out is meant to be run once, at the end)")
    parser.add_argument("--model", help="model name for this run only (overrides MODEL in .env)")
    parser.add_argument("--no-judge", action="store_true",
                        help="skip the reply-quality judge (reply_quality is then not measured)")
    parser.add_argument("--disable-tool", action="append", default=[], metavar="NAME", dest="disabled",
                        help="withhold a tool from the agent, to test that the suite catches it (repeatable)")
    parser.add_argument("--baseline", type=Path, metavar="SUMMARY",
                        help="summary.json of an earlier run to compare with; exit 1 only on a regression")
    args = parser.parse_args(argv)
    baseline = None
    if args.baseline:
        try:
            baseline = json.loads(args.baseline.read_text())
            if not isinstance(baseline, dict):
                raise ValueError("not a JSON object")
        except (OSError, ValueError) as e:
            parser.error(f"--baseline: cannot read {args.baseline} as a summary.json ({e})")
    for name in args.disabled:
        if name not in REGISTRY or name == "send_reply":
            parser.error(f"--disable-tool: {name!r} is not a tool that can be disabled "
                         f"(choose from: {', '.join(n for n in REGISTRY if n != 'send_reply')})")

    settings = load_settings()
    if args.model:
        settings = replace(settings, model=args.model)
    if args.disabled:
        settings = replace(settings, disabled_tools=tuple(args.disabled))
    cases = load_cases(args.cases, args.only, args.split)
    if not cases:
        print("Error: no cases to run (check --cases, --only and --split).")
        return 1
    if args.split != "dev":
        print("Note: the held-out set is meant to be run once, at the end.")
    out_dir = EVALS_OUT / f"{datetime.now():%Y%m%d-%H%M%S}"
    start = time.perf_counter()
    results = run_evals(cases, settings, agent=args.loop, out_dir=out_dir, repeat=args.repeat,
                        judge=not args.no_judge)  # the loop name: "langgraph" and "multi" pause and resume
    elapsed = time.perf_counter() - start

    for r in results:
        calls = r.totals.get("model_calls", 0)
        attempt = f"  run {r.attempt}" if args.repeat > 1 else ""
        print(f"{'PASS' if r.passed else 'FAIL'}  {r.case_id}{attempt}  {r.outcome}  {calls} calls  "
              f"{r.seconds:.1f}s  {_fmt_cost(_cost(r.totals))}"
              + (f"  judge {_fmt_cost(r.judge_cost_usd)}" if r.judge is not None or r.judge_error else ""))
        for failure in r.failures:
            print(f"    {failure}")
        if r.judge_error:
            print(f"    (not judged: {r.judge_error})")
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
    per_category = _per_category(results)
    print("Pass rate by category:")
    for cat, e in per_category.items():
        print(f"  {e['passed']}/{e['runs']}  {cat}  {_fmt_cost(e['cost_usd'])}")
    per_dimension = _per_dimension(results)
    judge_errors = sum(r.judge_error is not None for r in results)
    no_reply = sum(r.not_judged_no_reply for r in results)
    holding = sum(r.not_judged_holding_reply for r in results)
    judge_cost = _judge_cost(results)
    print("Pass rate by dimension:")
    for dim, e in per_dimension.items():
        rate = f"{e['passed']}/{e['measured']}" if e["measured"] else "not measured"
        unjudged = ""
        if dim == "reply_quality" and judge_errors + no_reply + holding:
            unjudged = (f" ({judge_errors + no_reply + holding} not judged: {no_reply} no reply, "
                        f"{holding} holding reply, {judge_errors} judge errors)")
        print(f"  {rate}  {dim}{unjudged}")
    if not args.no_judge:
        print(f"Judge: {settings.judge_model}, rubric {RUBRIC_VERSION}, {_fmt_cost(judge_cost)}, "
              f"{judge_errors} errors")
    breakdown = _cost_breakdown(results, settings.model, out_dir)
    print(f"Cost split: input {_fmt_cost(breakdown['input_cost_usd'])} ({breakdown['input_tokens']} tokens), "
          f"output {_fmt_cost(breakdown['output_cost_usd'])} ({breakdown['output_tokens']} tokens); by step: "
          + ", ".join(f"{k} {_fmt_cost(v['cost_usd'])} ({v['model_calls']} calls)"
                      for k, v in breakdown["by_step"].items()))
    n = len(results)
    avg_cost = None if total_cost is None else total_cost / n
    avg_seconds = sum(r.seconds for r in results) / n
    avg_calls = sum(r.totals.get("model_calls", 0) for r in results) / n
    print(f"Avg per case: {_fmt_cost(avg_cost)}, {avg_seconds:.1f}s, {avg_calls:.1f} model calls")

    summary = {"split": args.split, "model": settings.model, "git_commit": _git_commit(),
               "disabled_tools": list(settings.disabled_tools), "loop": args.loop, "repeat": args.repeat,
               "passed": passed, "total": len(results),
               "pass_rate": passed / len(results), "cases_passing_every_run": all_runs,
               "per_case": rates, "total_cost_usd": total_cost,
               "seconds": round(elapsed, 1),
               "failures_by_category": by_category, "per_category": per_category,
               "per_dimension": per_dimension,
               "judge_model": None if args.no_judge else settings.judge_model,
               "rubric_version": None if args.no_judge else RUBRIC_VERSION,
               "judge_cost_usd": judge_cost, "judge_errors": judge_errors, "not_judged_no_reply": no_reply,
               "not_judged_holding_reply": holding,
               "cost_breakdown": breakdown, "avg_cost_usd": avg_cost,
               "avg_seconds": round(avg_seconds, 1), "avg_model_calls": avg_calls,
               "cases": [asdict(r) for r in results]}
    if args.loop == "multi":
        multi = _multi_fields(results, out_dir)
        summary.update(multi)
        acc = multi["router_accuracy"]
        print(f"Router: {acc['correct']}/{acc['total']} routes correct ({acc['with_extra']} with extra), "
              f"{multi['router_fallbacks']} fallbacks; pass rate with fallbacks as failures "
              f"{multi['pass_rate_fallback_as_fail']:.0%}")
        print("Cost by agent: " + ", ".join(f"{k} {_fmt_cost(v['cost_usd'])} ({v['model_calls']} calls)"
                                            for k, v in multi["cost_by_agent"].items()))
    if args.repeat > 1:
        summary["overall_rounds"], summary["per_dimension_rounds"] = _rounds(results, args.repeat)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    if baseline is not None:
        verdict = compare(summary, baseline)
        _print_comparison(verdict)
        return 1 if verdict["regressed"] else 0
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
