"""H03: Telltale's own agent (the scanner harness): cost and latency per golden run, failures
by category before/after the H03 guards, and per-category golden-case pass rates.

Reads ``evals/data/h03/summary.json``, written by ``python -m telltale_evals.h03_golden
report`` from the budget-capped live golden run and the offline fault cases, so this suite
never spends. Re-measure: ``h03_golden run --profile before|after``, ``h03_golden cases``.
"""

from __future__ import annotations

import json

from telltale_evals.h03_golden import DATA
from telltale_evals.suite import EvalContext, SuiteResult, suite


@suite(
    "harness.own_agent",
    fast=True,
    needs="H03",
    description="Telltale's own agent: cost/latency per run, failure categories, case pass rates",
)
def harness_own_agent(ctx: EvalContext) -> SuiteResult:
    res = SuiteResult()
    path = DATA / "summary.json"
    if not path.is_file():
        res.notes.append("no evals/data/h03/summary.json: run `h03_golden report` first")
        return res
    s = json.loads(path.read_text())
    prof = s["profiles"]
    after = (prof.get("after") or {}).get("golden+targets")
    before = (prof.get("before") or {}).get("golden+targets")
    if after:
        res.add(
            "harness.cost_per_run.avg_usd",
            after["cost_usd"]["avg"],
            target="harness.cost_per_run.avg_usd",
            unit="$",
        )
        res.add(
            "harness.cost_per_run.p95_usd",
            after["cost_usd"]["p95"],
            target="harness.cost_per_run.p95_usd",
            unit="$",
        )
        res.add(
            "harness.latency_per_run.avg_s",
            after["wall_s"]["avg"],
            target="harness.latency_per_run.avg_s",
            unit="s",
        )
        res.add(
            "harness.latency_per_run.p95_s",
            after["wall_s"]["p95"],
            target="harness.latency_per_run.p95_s",
            unit="s",
        )
        res.add(
            "harness.failures.unrecovered_after",
            after["unrecovered"],
            target="harness.failures.report",
            detail={"by_category": after["unrecovered_by_category"], "runs": after["runs"]},
        )
    if before:
        res.add(
            "harness.failures.unrecovered_before",
            before["unrecovered"],
            target="harness.failures.report",
            detail={"by_category": before["unrecovered_by_category"], "runs": before["runs"]},
        )
    for name in ("before", "after"):
        rates = (prof.get(name) or {}).get("category_pass_rates") or {}
        for cat, row in rates.items():
            res.add(
                f"harness.case_pass_rate.{cat}.{name}",
                row["pass_rate"],
                target="harness.case_pass_rate",
                detail={"passed": row["passed"], "cases": row["cases"], "ids": row["ids"]},
            )
    res.notes.append(
        f"H03 spend so far ${s.get('spent_usd', 0):.3f} of $5.00 "
        "(ledger evals/data/h03/spend.jsonl)"
    )
    return res
