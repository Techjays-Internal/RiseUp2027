"""Summarise eval result files as markdown: per dimension, per run, and before/after.

python -m evals.report evals/results/eval-...-baseline.json
python -m evals.report --compare BEFORE.json AFTER.json
"""

import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from evals.grading import DIMENSIONS


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def by_run(rows: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    runs: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        runs[row.get("run", 1)].append(row)
    return dict(sorted(runs.items()))


def rate(rows: list[dict[str, Any]], dimension: str | None = None) -> float | None:
    if dimension is None:
        values = [row["passed"] for row in rows]
    else:
        values = [
            row["dimensions"][dimension]["passed"]
            for row in rows
            if row.get("dimensions", {}).get(dimension, {}).get("passed") is not None
        ]
    return 100 * sum(values) / len(values) if values else None


def spread(values: list[float]) -> str:
    if not values:
        return "n/a"
    mean = statistics.mean(values)
    if len(values) == 1:
        return f"{mean:.1f}%"
    return f"{mean:.1f}% (runs {min(values):.1f}-{max(values):.1f}, sd {statistics.stdev(values):.1f})"


def metric_rows(rows: list[dict[str, Any]]) -> dict[str, list[float]]:
    runs = by_run(rows)
    table: dict[str, list[float]] = {}
    for name in ("overall", *DIMENSIONS):
        dimension = None if name == "overall" else name
        values = [rate(run_rows, dimension) for run_rows in runs.values()]
        table[name] = [v for v in values if v is not None]
    return table


def cost_latency(rows: list[dict[str, Any]]) -> dict[str, float]:
    return {
        "cost_usd": statistics.mean(row["cost_usd"] for row in rows),
        "seconds": statistics.mean(row["seconds"] for row in rows),
        "p90_seconds": sorted(row["seconds"] for row in rows)[int(0.9 * (len(rows) - 1))],
        "tokens": statistics.mean(row["input_tokens"] + row["output_tokens"] for row in rows),
        "tool_calls": statistics.mean(row["tool_calls"] for row in rows),
    }


def flaky_cases(rows: list[dict[str, Any]]) -> list[tuple[str, int, int]]:
    results: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        results[row["id"]].append(row["passed"])
    return sorted(
        (case_id, sum(values), len(values))
        for case_id, values in results.items()
        if 0 < sum(values) < len(values)
    )


def always_failing(rows: list[dict[str, Any]]) -> list[str]:
    results: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        results[row["id"]].append(row["passed"])
    return sorted(case_id for case_id, values in results.items() if not any(values))


def summary(data: dict[str, Any]) -> str:
    rows = data["cases"]
    settings = data.get("settings", {})
    runs = by_run(rows)
    lines = [
        f"### {settings.get('label') or data['run_at']}",
        "",
        f"Model `{data['model']}`, split `{settings.get('split', '?')}`, "
        f"{len(runs)} run(s) of {len(rows) // max(len(runs), 1)} cases, "
        f"judge `{settings.get('judge_model')}`, "
        f"disabled tools {settings.get('disabled_tools') or 'none'}.",
        "",
        "| Dimension | Pass rate |",
        "| --- | --- |",
    ]
    for name, values in metric_rows(rows).items():
        lines.append(f"| {name} | {spread(values)} |")
    money = cost_latency(rows)
    lines += [
        "",
        f"Per case: ${money['cost_usd']:.3f}, {money['seconds']:.1f}s average "
        f"(p90 {money['p90_seconds']:.1f}s), {money['tokens']:,.0f} tokens, "
        f"{money['tool_calls']:.1f} tool calls.",
    ]
    categories = Counter(row["failure_category"] for row in rows if row["failure_category"])
    if categories:
        parts = ", ".join(f"{name} {count}" for name, count in categories.most_common())
        lines.append(f"Failure categories (all runs): {parts}.")
    judge_failures = Counter(
        criterion
        for row in rows
        for criterion, ok in row.get("dimensions", {}).get("quality", {}).get("criteria", {}).items()
        if not ok
    )
    if judge_failures:
        parts = ", ".join(f"{name} {count}" for name, count in judge_failures.most_common())
        lines.append(f"Judge criteria failed (all runs): {parts}.")
    flaky = flaky_cases(rows)
    if flaky:
        lines.append(
            "Flaky cases (passed some runs only): "
            + ", ".join(f"{case_id} {won}/{total}" for case_id, won, total in flaky)
            + "."
        )
    failing = always_failing(rows)
    if failing:
        lines.append("Failed every run: " + ", ".join(failing) + ".")
    return "\n".join(lines)


def compare(before: dict[str, Any], after: dict[str, Any]) -> str:
    def name(data):
        return data.get("settings", {}).get("label") or data["run_at"]

    lines = [
        f"| Metric | {name(before)} | {name(after)} | Change |",
        "| --- | --- | --- | --- |",
    ]
    old, new = metric_rows(before["cases"]), metric_rows(after["cases"])
    for metric in old:
        a = statistics.mean(old[metric]) if old[metric] else None
        b = statistics.mean(new[metric]) if new.get(metric) else None
        if a is None or b is None:
            continue
        lines.append(f"| {metric} | {a:.1f}% | {b:.1f}% | {b - a:+.1f} |")
    money_a, money_b = cost_latency(before["cases"]), cost_latency(after["cases"])
    lines.append(
        f"| cost per case | ${money_a['cost_usd']:.3f} | ${money_b['cost_usd']:.3f} | "
        f"{money_b['cost_usd'] - money_a['cost_usd']:+.3f} |"
    )
    lines.append(
        f"| seconds per case | {money_a['seconds']:.1f} | {money_b['seconds']:.1f} | "
        f"{money_b['seconds'] - money_a['seconds']:+.1f} |"
    )
    regressions = case_regressions(before["cases"], after["cases"])
    if regressions:
        lines += ["", "Cases that passed less often after: " + ", ".join(regressions) + "."]
    return "\n".join(lines)


def case_pass_rates(rows: list[dict[str, Any]]) -> dict[str, float]:
    results: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        results[row["id"]].append(row["passed"])
    return {case_id: sum(v) / len(v) for case_id, v in results.items()}


def case_regressions(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> list[str]:
    old, new = case_pass_rates(before), case_pass_rates(after)
    return [
        f"{case_id} {old[case_id]:.0%} -> {new[case_id]:.0%}"
        for case_id in sorted(set(old) & set(new))
        if new[case_id] < old[case_id]
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarise eval results as markdown.")
    parser.add_argument("results", type=Path, nargs="*")
    parser.add_argument("--compare", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
    args = parser.parse_args()
    if args.compare:
        print(compare(load(args.compare[0]), load(args.compare[1])))
        return 0
    for path in args.results:
        print(summary(load(path)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
