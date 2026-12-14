"""Eval runner: plays every case through the real pipeline and scores it with code checks.

    python -m evals.run                               all cases, once
    python -m evals.run --case payment-dispute-en     one case (repeatable)
    python -m evals.run --split holdout               only the held-out cases
    python -m evals.run --headline                    only the 10 headline "Current undo?" cases
    python -m evals.run --repeat 3                    each case 3 times, to see run-to-run variance
    python -m evals.run --model gemini-4-live         model swap: same cases, another model
    python -m evals.run --disable-tool get_payments   ablation: hide a tool; its cases should fail
    python -m evals.run --fault get_payments=down     fault injection for every case

Writes evals/reports/<timestamp>[-label]/report.json and report.md and prints a summary.
A case passes only if every one of its checks passes. Each failed check has a failure
category (see checks.CATEGORY), and the report counts runs per category.
Rescore a saved run offline, without a key: python -m evals.rescore <report dir>.
"""
from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from voicedesk.config import ROOT, load_settings
from voicedesk.domain import load_domain
from voicedesk.logs import quiet_logs

from .checks import categories, check_case

HEADLINE = 10                      # the first 10 cases in cases.json are the headline flow


def load_cases(domain) -> dict:
    data = json.loads((domain.root / "evals" / "cases.json").read_text())
    return {c["id"]: c for c in data["cases"]}


def week3_reports() -> list[Path]:
    """Committed runs made with the week 3 runner (they carry failure categories)."""
    out = []
    for d in sorted((ROOT / "evals" / "reports").iterdir()):
        f = d / "report.json"
        if f.exists() and "failures_by_category" in f.read_text()[:20000]:
            out.append(d)
    return out


def split_of(case: dict) -> str:
    return case.get("split", "dev")


async def run_case(settings, domain, case: dict, run: int) -> dict:
    from voicedesk.text_call import TextCall
    if case.get("faults"):                         # a case can make a tool fail on purpose
        settings = dataclasses.replace(settings, tool_faults={**settings.tool_faults, **case["faults"]})
    call = TextCall(settings, domain, case.get("caller"), channel="eval", meta={"case": case["id"], "run": run})
    error = None
    try:
        await call.start()
        for turn in case["turns"]:
            if call.session.ended:
                break
            if turn.startswith("#"):
                await call.press(turn[1:])
            else:
                await call.say(turn)
    except Exception as exc:                       # a crash is a failed case, not a crashed run
        error = repr(exc)
    finally:
        await call.hang_up()
    outcome = call.harness.outcome()
    events = call.call.tracer.events
    return score(case, run, outcome, events, call.call.tracer.summary(),
                 str(call.call.tracer.path.relative_to(ROOT)), error)


def score(case: dict, run: int, outcome: dict, events: list, summary: dict, trace: str,
          error: str | None = None) -> dict:
    """Score one finished call. Used by the live runner and by the offline rescorer."""
    checks = check_case(case["expect"], outcome, events)
    if error:
        checks["no_crash"] = (False, error)
    checks = {k: {"passed": ok, "detail": d} for k, (ok, d) in checks.items()}
    return {"case": case["id"], "run": run, "split": split_of(case),
            "passed": all(c["passed"] for c in checks.values()),
            "failure_categories": categories(checks), "checks": checks,
            "outcome": outcome, "summary": summary, "trace": trace}


def language_of(case: dict) -> str:
    return case["expect"].get("reply_language", "mixed")


def _rate(xs):
    return round(sum(xs) / len(xs), 3) if xs else None


def _pct(v):
    return "-" if v is None else f"{v:.0%}"


def write_report(results: list[dict], cases: dict, meta: dict, out_dir: Path, started: float) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    by_check, by_lang, by_case, by_split = (defaultdict(list) for _ in range(4))
    for r in results:
        by_case[r["case"]].append(r["passed"])
        by_lang[language_of(cases[r["case"]])].append(r["passed"])
        by_split[r.get("split", "dev")].append(r["passed"])
        for name, c in r["checks"].items():
            by_check[name].append(c["passed"])
    failed = [r for r in results if not r["passed"]]
    cat_runs = Counter(c for r in failed for c in r["failure_categories"])
    cat_cases = defaultdict(set)
    for r in failed:
        for c in r["failure_categories"]:
            cat_cases[c].add(r["case"])

    # Variance: per repeat, the pass rate; and the cases that both passed and failed.
    runs_by_index = defaultdict(list)
    for r in results:
        runs_by_index[r["run"]].append(r["passed"])
    per_repeat = {k: _rate(v) for k, v in sorted(runs_by_index.items())}
    flaky = sorted(c for c, v in by_case.items() if 0 < sum(v) < len(v))

    sm = [r["summary"] for r in results]
    first = [s["first_output_ms_median"] for s in sm if s.get("first_output_ms_median")]
    cost = [s["cost_usd_estimate"] for s in sm]
    cb = [s.get("cost_breakdown_usd") or {} for s in sm]
    report = {
        **meta,
        "runs": len(results), "cases": len(by_case),
        "pass_rate": _rate([r["passed"] for r in results]),
        "pass_rate_by_split": {k: _rate(v) for k, v in sorted(by_split.items())},
        "pass_rate_by_repeat": per_repeat,
        "pass_rate_spread": (round(max(per_repeat.values()) - min(per_repeat.values()), 3)
                             if len(per_repeat) > 1 else None),
        "flaky_cases": flaky,
        "failures_by_category": {c: {"runs": n, "cases": sorted(cat_cases[c])} for c, n in cat_runs.most_common()},
        "pass_rate_by_check": {k: _rate(v) for k, v in sorted(by_check.items())},
        "pass_rate_by_language": {k: _rate(v) for k, v in sorted(by_lang.items())},
        "pass_rate_by_case": {k: _rate(v) for k, v in by_case.items()},
        "avg_tool_calls": round(statistics.mean(s["tool_calls"] for s in sm), 2),
        "avg_tokens": round(statistics.mean(s["tokens_in"] + s["tokens_out"] for s in sm)),
        "avg_cost_usd_estimate": round(statistics.mean(cost), 5),
        "total_cost_usd_estimate": round(sum(cost), 4),
        "avg_cost_breakdown_usd": {
            "input": round(statistics.mean(c.get("input", 0) for c in cb), 5),
            "output": round(statistics.mean(c.get("output", 0) for c in cb), 5),
            "first_turn_input_tokens": round(statistics.mean(c.get("first_turn_input_tokens", 0) for c in cb)),
            "last_turn_input_tokens": round(statistics.mean(c.get("last_turn_input_tokens", 0) for c in cb))},
        "median_first_output_ms": round(statistics.median(first)) if first else None,
        "p90_first_output_ms": round(sorted(first)[int(0.9 * (len(first) - 1))]) if first else None,
        "wall_time_s": round(time.time() - started),
        "results": results,
    }
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    (out_dir / "report.md").write_text(render_md(report))
    return report


def render_md(report: dict) -> str:
    results = report["results"]
    title = f"# Eval report: {report.get('provider')} {report.get('model')}"
    if report.get("label"):
        title += f" ({report['label']})"
    lines = [title, ""]
    for k in ("disabled_tools", "tool_faults", "rescored_from"):
        if report.get(k):
            lines.append(f"- {k.replace('_', ' ').capitalize()}: `{report[k]}`")
    lines += [
        f"- Pass rate: **{_pct(report['pass_rate'])}** ({sum(r['passed'] for r in results)}/{len(results)} runs, "
        f"{report['cases']} cases). By split: "
        + ", ".join(f"{k} {_pct(v)}" for k, v in report["pass_rate_by_split"].items()),
        f"- Avg tool calls {report['avg_tool_calls']}, avg tokens {report['avg_tokens']}, avg est. cost "
        f"${report['avg_cost_usd_estimate']} (input ${report['avg_cost_breakdown_usd']['input']}, output "
        f"${report['avg_cost_breakdown_usd']['output']}), total ${report['total_cost_usd_estimate']}",
        f"- Input tokens per turn grow from {report['avg_cost_breakdown_usd']['first_turn_input_tokens']} "
        f"(first) to {report['avg_cost_breakdown_usd']['last_turn_input_tokens']} (last) on average",
        f"- First output: median {report['median_first_output_ms']} ms, p90 {report['p90_first_output_ms']} ms",
    ]
    if report.get("pass_rate_spread") is not None:
        lines.append(f"- Variance: pass rate per repeat {report['pass_rate_by_repeat']}, spread "
                     f"{_pct(report['pass_rate_spread'])}; flaky cases: {', '.join(report['flaky_cases']) or 'none'}")
    lines += ["", "## Failures by category", "", "| Category | Failed runs | Cases |", "|---|---|---|"]
    lines += [f"| {c} | {v['runs']} | {', '.join(v['cases'])} |" for c, v in report["failures_by_category"].items()] \
        or ["| none | 0 | - |"]
    lines += ["", "## Runs", "", "| Case | Split | Passed | Failed checks | Trace |", "|---|---|---|---|---|"]
    for r in results:
        failed = "; ".join(f"{k}: {c['detail']}" for k, c in r["checks"].items() if not c["passed"]) or "-"
        lines.append(f"| {r['case']} (run {r['run']}) | {r.get('split', 'dev')} | {'✅' if r['passed'] else '❌'} "
                     f"| {failed} | {r['trace']} |")
    lines += ["", "| Check | Pass rate |", "|---|---|"] + [f"| {k} | {_pct(v)} |" for k, v in report["pass_rate_by_check"].items()]
    lines += ["", "| Reply language | Pass rate |", "|---|---|"] + [f"| {k} | {_pct(v)} |" for k, v in report["pass_rate_by_language"].items()]
    return "\n".join(lines) + "\n"


def parse_faults(items) -> dict:
    out = {}
    for item in items or []:
        name, _, mode = item.partition("=")
        if mode not in {"down", "flaky", "slow", "empty"}:
            raise SystemExit(f"--fault {item}: mode must be down, flaky, slow or empty")
        out[name] = mode
    return out


async def main_async(args) -> int:
    settings = load_settings()
    overrides = {}
    if args.model:
        overrides["openai_model" if settings.provider == "openai" else "gemini_model"] = args.model
    if args.disable_tool:
        overrides["disabled_tools"] = tuple(args.disable_tool)
    if args.fault:
        overrides["tool_faults"] = parse_faults(args.fault)
    settings = dataclasses.replace(settings, **overrides)
    domain = load_domain(settings.domain)
    cases = load_cases(domain)
    chosen = list(cases.values())
    if args.headline:
        chosen = chosen[:HEADLINE]
    if args.split != "all":
        chosen = [c for c in chosen if split_of(c) == args.split]
    if args.case:
        chosen = [cases[c] for c in args.case]
    jobs = [(c, run) for run in range(1, args.repeat + 1) for c in chosen]
    sem = asyncio.Semaphore(args.concurrency or settings.eval_concurrency)
    started = time.time()

    async def one(case, run):
        async with sem:
            r = await run_case(settings, domain, case, run)
            mark = "PASS" if r["passed"] else "FAIL"
            failed = ", ".join(k for k, c in r["checks"].items() if not c["passed"])
            print(f"[{mark}] {case['id']} (run {run}){'  failed: ' + failed if failed else ''}", flush=True)
            return r

    results = await asyncio.gather(*(one(c, r) for c, r in jobs))
    stamp = time.strftime("%Y%m%d-%H%M%S") + (f"-{args.label}" if args.label else "")
    out_dir = ROOT / "evals" / "reports" / stamp
    meta = {"provider": settings.provider, "model": settings.model, "domain": settings.domain,
            "label": args.label, "disabled_tools": list(settings.disabled_tools),
            "tool_faults": settings.tool_faults, "repeat": args.repeat,
            "prices_usd_per_m": [settings.price_in_per_m, settings.price_out_per_m]}
    report = write_report(list(results), cases, meta, out_dir, started)
    print(f"\nPass rate {_pct(report['pass_rate'])} over {report['runs']} runs | by split: "
          + ", ".join(f"{k} {_pct(v)}" for k, v in report["pass_rate_by_split"].items()))
    print("Failures by category: " + (", ".join(f"{c} {v['runs']}" for c, v in report["failures_by_category"].items()) or "none"))
    print(f"Median first output {report['median_first_output_ms']} ms | avg tool calls {report['avg_tool_calls']} | "
          f"avg tokens {report['avg_tokens']} | total est. cost ${report['total_cost_usd_estimate']}")
    print(f"Report: {out_dir.relative_to(ROOT)}/report.md")
    return 0 if report["pass_rate"] == 1.0 or args.no_fail else 1


def main():
    parser = argparse.ArgumentParser(prog="evals.run")
    parser.add_argument("--case", action="append", help="run only this case id (repeatable)")
    parser.add_argument("--split", choices=["dev", "holdout", "all"], default="all")
    parser.add_argument("--headline", action="store_true", help="only the headline cases")
    parser.add_argument("--repeat", type=int, default=1, help="runs per case")
    parser.add_argument("--model", help="model swap: override the realtime model for this run")
    parser.add_argument("--disable-tool", action="append", help="ablation: hide this tool from the model")
    parser.add_argument("--fault", action="append", help="fault injection, tool=down|flaky|slow|empty")
    parser.add_argument("--label", help="suffix for the report folder, e.g. baseline or swap-gemini-4-live")
    parser.add_argument("--concurrency", type=int, default=0, help="parallel calls (default EVAL_CONCURRENCY)")
    parser.add_argument("--no-fail", action="store_true", help="exit 0 even if some cases fail")
    args = parser.parse_args()
    quiet_logs()
    sys.exit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
