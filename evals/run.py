"""Eval runner: plays every case through the real pipeline and scores it with code checks.

    python -m evals.run                         all cases, once
    python -m evals.run --case payment-dispute-en --case disconnected-hi
    python -m evals.run --repeat 3              each case 3 times, to see run-to-run variance

Writes evals/reports/<timestamp>/report.json and report.md and prints a summary.
A case passes only if every one of its checks passes.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

from voicedesk.config import ROOT, load_settings
from voicedesk.domain import load_domain
from voicedesk.logs import quiet_logs

from .checks import check_case


async def run_case(settings, domain, case: dict, run: int) -> dict:
    from voicedesk.text_call import TextCall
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
    checks = check_case(case["expect"], outcome, events)
    if error:
        checks["no_crash"] = (False, error)
    summary = call.call.tracer.summary()
    return {"case": case["id"], "run": run, "passed": all(ok for ok, _ in checks.values()),
            "checks": {k: {"passed": ok, "detail": d} for k, (ok, d) in checks.items()},
            "outcome": outcome, "summary": summary, "trace": str(call.call.tracer.path.relative_to(ROOT))}


def language_of(case: dict) -> str:
    return case["expect"].get("reply_language", "mixed")


def write_report(results: list[dict], cases: dict, settings, out_dir: Path, started: float) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    by_check: dict[str, list[bool]] = defaultdict(list)
    by_lang: dict[str, list[bool]] = defaultdict(list)
    by_case: dict[str, list[bool]] = defaultdict(list)
    for r in results:
        by_case[r["case"]].append(r["passed"])
        by_lang[language_of(cases[r["case"]])].append(r["passed"])
        for name, c in r["checks"].items():
            by_check[name].append(c["passed"])
    rate = lambda xs: round(sum(xs) / len(xs), 3) if xs else None
    first = [r["summary"]["first_output_ms_median"] for r in results if r["summary"]["first_output_ms_median"]]
    report = {
        "provider": settings.provider, "model": settings.model, "domain": settings.domain,
        "runs": len(results), "cases": len(by_case),
        "pass_rate": rate([r["passed"] for r in results]),
        "pass_rate_by_check": {k: rate(v) for k, v in sorted(by_check.items())},
        "pass_rate_by_language": {k: rate(v) for k, v in sorted(by_lang.items())},
        "pass_rate_by_case": {k: rate(v) for k, v in by_case.items()},
        "avg_tool_calls": round(statistics.mean(r["summary"]["tool_calls"] for r in results), 2),
        "avg_tokens": round(statistics.mean(r["summary"]["tokens_in"] + r["summary"]["tokens_out"] for r in results)),
        "avg_cost_usd_estimate": round(statistics.mean(r["summary"]["cost_usd_estimate"] for r in results), 5),
        "median_first_output_ms": round(statistics.median(first)) if first else None,
        "wall_time_s": round(time.time() - started),
        "results": results,
    }
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    lines = [f"# Eval report: {settings.provider} {settings.model}", "",
             f"- Pass rate: **{report['pass_rate']:.0%}** ({sum(r['passed'] for r in results)}/{len(results)} runs, {len(by_case)} cases)",
             f"- Avg tool calls {report['avg_tool_calls']}, avg tokens {report['avg_tokens']}, "
             f"avg est. cost ${report['avg_cost_usd_estimate']}, median first output {report['median_first_output_ms']} ms", "",
             "| Case | Passed | Failed checks | Trace |", "|---|---|---|---|"]
    for r in results:
        failed = "; ".join(f"{k}: {c['detail']}" for k, c in r["checks"].items() if not c["passed"]) or "-"
        lines.append(f"| {r['case']} (run {r['run']}) | {'✅' if r['passed'] else '❌'} | {failed} | {r['trace']} |")
    lines += ["", "| Check | Pass rate |", "|---|---|"] + [f"| {k} | {v:.0%} |" for k, v in report["pass_rate_by_check"].items()]
    lines += ["", "| Reply language | Pass rate |", "|---|---|"] + [f"| {k} | {v:.0%} |" for k, v in report["pass_rate_by_language"].items()]
    (out_dir / "report.md").write_text("\n".join(lines) + "\n")
    return report


async def main_async(args) -> int:
    settings = load_settings()
    domain = load_domain(settings.domain)
    data = json.loads((domain.root / "evals" / "cases.json").read_text())
    cases = {c["id"]: c for c in data["cases"]}
    chosen = [cases[c] for c in args.case] if args.case else list(cases.values())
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
    out_dir = ROOT / "evals" / "reports" / time.strftime("%Y%m%d-%H%M%S")
    report = write_report(list(results), cases, settings, out_dir, started)
    print(f"\nPass rate {report['pass_rate']:.0%} over {report['runs']} runs | by check: "
          + ", ".join(f"{k} {v:.0%}" for k, v in report["pass_rate_by_check"].items()))
    print(f"Median first output {report['median_first_output_ms']} ms | avg tool calls {report['avg_tool_calls']} | "
          f"avg tokens {report['avg_tokens']} | avg est. cost ${report['avg_cost_usd_estimate']}")
    print(f"Report: {out_dir.relative_to(ROOT)}/report.md")
    return 0 if report["pass_rate"] == 1.0 or args.no_fail else 1


def main():
    parser = argparse.ArgumentParser(prog="evals.run")
    parser.add_argument("--case", action="append", help="run only this case id (repeatable)")
    parser.add_argument("--repeat", type=int, default=1, help="runs per case")
    parser.add_argument("--concurrency", type=int, default=0, help="parallel calls (default EVAL_CONCURRENCY)")
    parser.add_argument("--no-fail", action="store_true", help="exit 0 even if some cases fail")
    args = parser.parse_args()
    quiet_logs()
    sys.exit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
