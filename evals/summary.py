"""Per-run summary of an eval run: wall time, tokens and estimated cost.

Each case's run totals are summed up for all runs and per group
(design 8.3). Scripted runs have no tokens and no cost, so the summary
flags them, and a report of it shows the harness timing only.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter

from agent.pricing import SCRIPTED_BASIS
from agent.trace import NO_CALLS_BASIS

GROUPS = ("answered", "refused", "fault")
# The failure each case guards against (docs/failure-analysis-week2.md).
# The first six are the Week 2 categories; "judgment" is a correction
# that is worse than the raw forecast, "out_of_scope" and "injection"
# are questions the agent must refuse.
CATEGORIES = (
    "wrong_tool",
    "bad_arguments",
    "gave_up_early",
    "looped",
    "hallucinated",
    "harness_crash",
    "judgment",
    "out_of_scope",
    "injection",
)
SCRIPTED_LABEL = "scripted stand-in: no tokens, no cost"


def p95(values: list[float]) -> float:
    """The 95th percentile by nearest rank.

    Args:
        values: At least one value, in any order.

    Returns:
        The smallest value with at least 95% of the values at or below
        it.
    """
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def stats(rows: list[dict]) -> dict:
    """Summarize some result rows.

    Args:
        rows: Result rows with ``passed``; a row that has ``totals``
            also has ``ended_by``. A crashed case's row has neither.

    Returns:
        ``n``, ``passed`` and the ``ended_by`` counts over every row, a
        crash counted as "crashed" and a run with no ``ended_by`` as
        "unknown". When any row has totals, also ``wall_ms`` (mean,
        median, p95, min, max), ``mean_tokens`` and ``est_cost_usd``
        (mean and total) over those rows only; ``est_cost_usd`` is None
        when any of them has no estimate.
    """
    totals = [r["totals"] for r in rows if "totals" in r]
    out = {
        "n": len(rows),
        "passed": sum(r["passed"] for r in rows),
        "ended_by": dict(Counter(_ended_by(r) for r in rows)),
    }
    if not totals:
        return out
    wall = [t["wall_ms"] for t in totals]
    out["wall_ms"] = {
        "mean": round(statistics.fmean(wall), 1),
        "median": round(statistics.median(wall), 1),
        "p95": p95(wall),
        "min": min(wall),
        "max": max(wall),
    }
    out["mean_tokens"] = {
        k: round(statistics.fmean(t[f"{k}_tokens"] for t in totals), 1)
        for k in ("input", "output")
    }
    costs = [t["est_cost_usd"] for t in totals]
    # A sum that leaves out the unpriced runs would look complete.
    out["est_cost_usd"] = (
        None
        if None in costs
        else {"mean": round(statistics.fmean(costs), 6), "total": round(sum(costs), 6)}
    )
    return out


def _ended_by(row: dict) -> str:
    """How a row's run ended, for the counts."""
    if "totals" not in row:
        return "crashed"
    return row.get("ended_by") or "unknown"


def summarize(rows: list[dict]) -> dict:
    """Summarize an eval run for all runs and per group.

    Args:
        rows: The run's result rows, each with its ``group``, one of
            ``GROUPS``.

    Returns:
        ``scripted`` (every run that made a model call made it to the
        scripted stand-in), then the ``stats`` of ``all`` the rows and
        of each group.
    """
    bases = [r["totals"]["cost_basis"] for r in rows if "totals" in r]
    bases = [b for b in bases if b != NO_CALLS_BASIS]
    by_group = {g: stats([r for r in rows if r["group"] == g]) for g in GROUPS}
    return {
        "scripted": bool(bases) and all(b == SCRIPTED_BASIS for b in bases),
        "all": stats(rows),
        **by_group,
    }


def group_of(case: dict) -> str:
    """Name the summary group an eval case belongs to.

    Args:
        case: One entry of ``cases.json``.

    Returns:
        "fault" for a case with a ``fault`` field, otherwise "answered"
        for an ``ok`` case and "refused" for an ``unsupported`` one.
    """
    if "fault" in case:
        return "fault"
    return "answered" if case["expect"] == "ok" else "refused"


def report(runs: dict) -> list[str]:
    """Lay out a summary as a markdown table, one group per row.

    Args:
        runs: The output of ``summarize``.

    Returns:
        The table's lines; for a scripted run, the scripted label comes
        first, then a blank line, and the token and cost columns are
        left out.
    """
    priced = not runs["scripted"]
    head = ["Group", "n", "Passed", "Wall ms mean", "median", "p95", "min", "max"]
    if priced:
        head += ["Mean tokens in", "Mean tokens out", "Est. cost mean", "Est. cost total"]
    lines = ["| " + " | ".join([*head, "ended_by"]) + " |", "|" + "---|" * (len(head) + 1)]
    for name in ("all", *GROUPS):
        s = runs[name]
        timed = "wall_ms" in s
        cells = [name, s["n"], s["passed"], *(s["wall_ms"].values() if timed else ["-"] * 5)]
        if priced:
            cost = s.get("est_cost_usd")
            if not timed:
                cells += ["-"] * 4
            elif cost is None:
                cells += [*s["mean_tokens"].values(), "n/a", "n/a"]
            else:
                cells += [*s["mean_tokens"].values(), f"${cost['mean']:.4f}"]
                cells.append(f"${cost['total']:.4f}")
        cells.append(", ".join(f"{k} {v}" for k, v in sorted(s["ended_by"].items())) or "-")
        lines.append("| " + " | ".join(map(str, cells)) + " |")
    return [SCRIPTED_LABEL, "", *lines] if runs["scripted"] else lines


def by_category(rows: list[dict]) -> dict:
    """Count passes per failure category.

    Args:
        rows: Result rows, each with ``passed`` and its case's
            ``category``.

    Returns:
        Every name in ``CATEGORIES``, in that order, to ``n``, ``passed``
        and the ids of the cases that failed. A category with no case
        has ``n`` 0, so a gap in the golden set shows.
    """
    out: dict[str, dict] = {c: {"n": 0, "passed": 0, "failed": []} for c in CATEGORIES}
    for r in rows:
        c = out[r["category"]]
        c["n"] += 1
        c["passed"] += r["passed"]
        if not r["passed"]:
            c["failed"].append(r["id"])
    return out


def category_report(cats: dict) -> list[str]:
    """Lay out ``by_category`` as a markdown table with a pass rate per row.

    Args:
        cats: The output of ``by_category``.

    Returns:
        The table's lines; a category with no case reads "no case yet".
    """
    lines = ["| Category | n | Passed | Pass rate | Failed cases |", "|---|---|---|---|---|"]
    for name, c in cats.items():
        rate = f"{100 * c['passed'] / c['n']:.0f}%" if c["n"] else "no case yet"
        failed = ", ".join(c["failed"]) or "-"
        lines.append(f"| {name} | {c['n']} | {c['passed']} | {rate} | {failed} |")
    return lines
