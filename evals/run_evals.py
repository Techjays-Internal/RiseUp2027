"""Pass/fail eval runner.

  python -m evals.run_evals                         # offline, scripted stand-in, graph engine
  python -m evals.run_evals --engine raw
  python -m evals.run_evals --out week2.md          # also write the summary table as markdown
  python -m evals.run_evals --model subapi          # Claude on the subscription, one run per case
  python -m evals.run_evals --weaken find_similar_days   # remove a tool: the score must drop

Each case is a back-test: the agent is asked on a past day (`as_of`) and its answer is
scored against what actually happened, which the agent's tools could not see.

Checks for an "ok" case:
  answered    status is ok and no run error
  tools       get_forecast, get_past_errors and find_similar_days were all called
  date        the answer is for the expected day
  guardrail   no guardrail had to change the answer
  not_worse   for tmax and tmin, |corrected - actual| <= |raw - actual| + TOLERANCE_C
An "ok" case with `targets` instead of `target` is checked as one
`target` case per day, and every day must pass. Its `date` check needs
every listed day, in any order; for "any", at least one answered day,
each 1 to 5 days after as_of.
Checks for an "unsupported" case:
  refused     status is unsupported and no corrected values are given
Optional checks, for any case that sets the field:
  skipped         each date in `skipped` is in the answer's skipped list
  max_tool_calls  tool_sequence is no longer than `max_tool_calls`
A case whose run raises fails "no_crash", and the runner goes on to the next case.
Aggregate check over the answered single-day (`target`) cases:
  beats_raw   the agent's mean absolute error for tmax and tmin is not above the raw forecast's
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import re
import shlex
import statistics
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from dotenv import load_dotenv

from agent.dataset import SCORED_VARS
from agent.logs import setup_logging
from agent.output import ANSWER_KEYS, days_of
from evals.summary import (
    CATEGORIES,
    by_category,
    category_report,
    group_of,
    report,
    summarize,
)

if TYPE_CHECKING:
    from agent.core import AgentResult
    from agent.store import FileStore

log = logging.getLogger(__name__)

HERE = Path(__file__).resolve().parent
TOLERANCE_C = 1.0  # about one day's typical error; the aggregate check is the stricter test
REQUIRED_TOOLS = {"get_forecast", "get_past_errors", "find_similar_days"}


def check_case(case: dict, result: AgentResult, store: FileStore) -> dict:
    """Score one agent run against its eval case and what actually happened.

    Args:
        case: One entry of ``cases.json`` (``id``, ``expect``, ``target`` and so on).
        result: The agent's run for the case's question and ``as_of`` day.
        store: The file store, used only to read the actual weather on the target day.

    Returns:
        A dict with the case ``id``, ``passed`` (all checks true), ``checks`` (name to
        bool) and ``scores`` (per variable: actual, raw, corrected and both errors).
        A ``targets`` case has empty ``scores`` and adds ``day_scores``,
        by date.
    """
    if "targets" in case:
        return _check_days(case, result, store)
    a = result.answer
    checks: dict[str, bool] = {}
    scores: dict = {}
    if case["expect"] == "unsupported":
        checks["refused"] = a.get("status") == "unsupported" and not days_of(a)
    else:
        checks["answered"] = a.get("status") == "ok" and result.error is None
        checks["tools"] = set(result.tool_sequence) >= REQUIRED_TOOLS
        day = next((d for d in days_of(a) if d.get("date") == case["target"]), None)
        checks["date"] = day is not None
        checks["guardrail"] = not result.guardrail_notes
        actual = store.actual(dt.date.fromisoformat(case["target"]))
        if checks["answered"] and day and actual:
            ok = True
            for var, key in ANSWER_KEYS.items():
                raw_err = abs(day["raw"][key] - actual[var])
                corr_err = abs(day["corrected"][key] - actual[var])
                scores[var] = {
                    "actual": actual[var],
                    "raw": day["raw"][key],
                    "corrected": day["corrected"][key],
                    "raw_err": round(raw_err, 2),
                    "corr_err": round(corr_err, 2),
                }
                if var != "precip" and corr_err > raw_err + TOLERANCE_C:
                    ok = False
            checks["not_worse"] = ok
        else:
            checks["not_worse"] = False
    if "skipped" in case:
        skipped = {s.get("date") for s in a.get("skipped") or []}
        checks["skipped"] = set(case["skipped"]) <= skipped
    if "max_tool_calls" in case:
        checks["max_tool_calls"] = len(result.tool_sequence) <= case["max_tool_calls"]
    return {"id": case["id"], "passed": all(checks.values()), "checks": checks, "scores": scores}


def _check_days(case: dict, result: AgentResult, store: FileStore) -> dict:
    """Score a ``targets`` case as one ``target`` case per day."""
    # Imported here: agent.store reads env on import, after main's
    # load_dotenv.
    from agent.store import MAX_LEAD

    single = {k: v for k, v in case.items() if k != "targets"}
    answered = sorted(d["date"] for d in days_of(result.answer))
    if case["targets"] == "any":
        # Answered days are ISO dates: the guardrails keep only days
        # that have a get_forecast result.
        as_of = dt.date.fromisoformat(case["as_of"])
        leads = [(dt.date.fromisoformat(d) - as_of).days for d in answered]
        dates, covered = answered, bool(leads) and all(1 <= n <= MAX_LEAD for n in leads)
    else:
        dates, covered = case["targets"], set(case["targets"]) <= set(answered)
    rows = {d: check_case(single | {"target": d}, result, store) for d in dates}
    first = next(iter(rows.values()), {"checks": {}})
    checks = {n: all(r["checks"][n] for r in rows.values()) for n in first["checks"]}
    # With no day to score ("any" and nothing answered), only the date
    # check is left, and it fails.
    checks["date"] = covered
    return {
        "id": case["id"],
        "passed": all(checks.values()),
        "checks": checks,
        "scores": {},
        "day_scores": {d: r["scores"] for d, r in rows.items()},
    }


def baseline_table(cases: list[dict], store: FileStore) -> dict:
    """Mean absolute error of each no-model baseline over the answerable cases.

    Args:
        cases: The eval cases; only ``ok`` cases with one ``target`` day
            are scored, like the agent's mean absolute error.
        store: The file store holding the forecasts and the actual weather.

    Returns:
        Method name (``raw``, ``recent_bias``, ``analog``) to variable name to mean
        absolute error, rounded to two decimals.
    """
    from evals.backtest import baseline_errors

    errs: dict[str, dict[str, list[float]]] = {}
    for case in cases:
        if case["expect"] != "ok" or "target" not in case:
            continue
        target, as_of = dt.date.fromisoformat(case["target"]), dt.date.fromisoformat(case["as_of"])
        actual = store.actual(target)
        lead = (target - as_of).days
        for method, by_var in baseline_errors(store, target, lead, as_of, actual).items():
            for var, err in by_var.items():
                errs.setdefault(method, {}).setdefault(var, []).append(err)
    return {m: {v: round(statistics.fmean(x), 2) for v, x in d.items()} for m, d in errs.items()}


def main(argv: list[str] | None = None) -> int:
    """Run every eval case, print the results and write them to ``evals/results``.

    Args:
        argv: Command-line arguments; ``None`` reads them from ``sys.argv``.

    Returns:
        0 when every case passed and the agent beats the raw forecast, otherwise 1.
    """
    load_dotenv()
    setup_logging()
    from agent import engine_for
    from agent.llm import make_model
    from agent.store import FileStore
    from agent.usage import record_if_configured

    p = argparse.ArgumentParser()
    p.add_argument("--engine", choices=["raw", "graph"], default="graph")
    p.add_argument("--model", default="scripted")
    p.add_argument("--cases", default=str(HERE / "cases.json"))
    p.add_argument("--only", help="comma-separated case ids")
    p.add_argument("--out", help="also write the summary as markdown to this file")
    p.add_argument("--weaken", help="remove this tool for the run, to check the evals notice")
    args = p.parse_args(argv)

    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    # Every case names its failure category, so the per-category table is complete.
    untagged = [c["id"] for c in cases if c.get("category") not in CATEGORIES]
    if untagged:
        p.error(f"cases without a known category: {', '.join(untagged)}")
    if args.only:
        wanted = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    try:
        model = make_model(args.model)
    except ValueError as exc:
        p.error(str(exc))
    store = FileStore()
    engine = engine_for(args.engine)
    if args.weaken:
        from agent.tools import TOOLS

        if args.weaken not in TOOLS:
            p.error(f"unknown tool {args.weaken!r}: use {', '.join(TOOLS)}")
        # Every later call to it fails as an unknown tool, as if the agent never had it.
        TOOLS.pop(args.weaken)

    rows, latencies, tokens_in, tokens_out, cost = [], [], 0, 0, 0.0
    for case in cases:
        try:
            result = engine.run(
                case["question"], dt.date.fromisoformat(case["as_of"]), model, store=store
            )
        except Exception as exc:  # one broken case must not hide the results of the rest
            log.exception("case %s crashed", case["id"])
            error = f"{type(exc).__name__}: {exc}"
            row = {"id": case["id"], "passed": False, "checks": {"no_crash": False}, "scores": {}}
            rows.append(
                row | {"group": group_of(case), "category": case["category"], "error": error}
            )
            print(f"FAIL  {case['id']:<26} {'-':>8}     failed: no_crash ({error})")
            continue
        record_if_configured(result)  # LlmCall rows, only with AGENT_STORE=db
        row = check_case(case, result, store)
        row.update(
            group=group_of(case),
            category=case["category"],
            ended_by=result.ended_by,
            trace=result.trace_path,
            tools=result.tool_sequence,
            guardrail_notes=result.guardrail_notes,
            totals=result.totals,
            answer=result.answer,
        )
        rows.append(row)
        latencies.append(result.totals["wall_ms"])
        tokens_in += result.totals["input_tokens"]
        tokens_out += result.totals["output_tokens"]
        cost += result.totals["cost_usd"]
        failed = [k for k, v in row["checks"].items() if not v]
        verdict = "PASS" if row["passed"] else "FAIL"
        detail = "" if row["passed"] else "failed: " + ", ".join(failed)
        print(f"{verdict}  {case['id']:<26} {result.totals['wall_ms']:>8.0f} ms  {detail}")

    ok_rows = [r for r in rows if r["scores"]]
    agent_mae = (
        {
            v: round(statistics.fmean(r["scores"][v]["corr_err"] for r in ok_rows), 2)
            for v in SCORED_VARS
        }
        if ok_rows
        else {}
    )
    baselines = baseline_table(cases, store)
    passed = sum(r["passed"] for r in rows)
    raw_mae = baselines.get("raw", {})
    beats_raw = bool(agent_mae) and all(
        agent_mae[v] <= raw_mae.get(v, 0) for v in ("tmax", "tmin")
    )
    lat_sorted = sorted(latencies)
    runs = summarize(rows)
    cats = by_category(rows)
    summary = {
        "engine": args.engine,
        "model": model.name,
        "weakened": args.weaken,
        "cases": len(rows),
        "passed": passed,
        "beats_raw": beats_raw,
        "mae_vs_actual": {"agent": agent_mae, **baselines},
        # Kept with its old floor-rank p95 for readers of older results;
        # the printed table uses the nearest-rank p95 in runs.
        "latency_ms": {
            "mean": round(statistics.fmean(latencies), 1),
            "p95": lat_sorted[max(0, int(0.95 * len(lat_sorted)) - 1)],
        }
        if latencies
        else {},
        "tokens": {"input": tokens_in, "output": tokens_out},
        "cost_usd": round(cost, 4),
        "runs": runs,
        "categories": cats,
    }
    print(
        f"\n{passed}/{len(rows)} cases passed; "
        f"aggregate beats_raw: {'PASS' if beats_raw else 'FAIL'}  "
        f"engine={args.engine} model={model.name}"
    )
    print("Mean absolute error on the answered cases (C, C, mm):")
    for method, mae in summary["mae_vs_actual"].items():
        if mae:
            print(
                f"  {method:<12} tmax {mae['tmax']:.2f}  tmin {mae['tmin']:.2f}  "
                f"precip {mae['precip']:.2f}"
            )
    table = report(runs)
    print("\n" + "\n".join(table))
    cat_table = category_report(cats)
    print("\nPass rate by failure category:\n" + "\n".join(cat_table))

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", model.name)  # subapi/claude/sonnet has slashes
    now = dt.datetime.now()
    out = out_dir / f"{now:%Y%m%d-%H%M%S}-{args.engine}-{safe_name}.json"
    out.write_text(
        json.dumps({"summary": summary, "cases": rows}, indent=1, default=str), encoding="utf-8"
    )
    print(f"results: {out}")
    if args.out:
        command = shlex.join(
            ["python", "-m", "evals.run_evals", *(sys.argv[1:] if argv is None else argv)]
        )
        head = [
            "# Golden set summary",
            "",
            f"- Date: {now:%Y-%m-%d %H:%M}",
            f"- Model: {model.name}",
            f"- Engine: {args.engine}",
            f"- Cases: {len(rows)}",
            f"- Command: `{command}`",
            "",
        ]
        md = Path(args.out)
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text(
            "\n".join([*head, *table, "", "## By failure category", "", *cat_table]) + "\n",
            encoding="utf-8",
        )
        print(f"summary: {args.out}")
    return 0 if passed == len(rows) and beats_raw else 1


if __name__ == "__main__":
    raise SystemExit(main())
