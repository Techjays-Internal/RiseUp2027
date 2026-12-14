"""Eval results files: used by the CLI (writing + one-line summary)."""
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from standup_copilot.domain.entities.failure_category import CATEGORIES, rates_by_category
from standup_copilot.domain.rules.dimensions import DIMENSIONS, total
from standup_copilot.domain.usecases.run_eval_suite import SuiteResult
from standup_copilot.domain.usecases.run_research_evals import ResearchSuiteResult

RESULTS_DIR = Path("evals/results")


def format_summary(passed: int, total: int, pass_rate: float, failed: int, errored: int,
                   engine: str, model: str) -> str:
    return (f"pass {passed}/{total} ({pass_rate:.0%}) · "
            f"fail {failed} · error {errored} · {engine} · {model}")


def category_lines(results) -> list[str]:
    """Pass rate per failure category, with the playbook category it belongs to."""
    lines = ["by failure category:"]
    for rate in rates_by_category(results):
        info = CATEGORIES.get(rate.category)
        playbook = f"  ({info.playbook})" if info else ""
        lines.append(f"  {rate.category:<23} {rate.passed}/{rate.total} "
                     f"({rate.pass_rate:.0%}){playbook}")
    return lines


DIMENSION_LABELS = {
    "completeness": "completeness (recall)", "faithfulness": "faithfulness (precision)",
    "owner_date": "owner & date accuracy", "tracker_hygiene": "tracker hygiene",
    "safety": "safety (injection)"}


def dimension_lines(results) -> list[str]:
    """One line per quality dimension, summed over the suite; n/a when nothing applies."""
    counts = total(r.dimensions for r in results if r.dimensions)
    scores = counts.scores()
    lines = ["by quality dimension:"]
    for d in DIMENSIONS:
        value = scores[d]
        lines.append(f"  {DIMENSION_LABELS[d]:<25} " + ("n/a" if value is None else f"{value:.0%}"))
    rate = scores["hallucination_rate"]
    lines.append(f"  {'hallucination rate':<25} " + ("n/a" if rate is None else f"{rate:.0%}")
                 + f"   duplicates: {counts.duplicates}")
    return lines


def trajectory_lines(results) -> list[str]:
    runs = [r.trajectory for r in results if r.trajectory]
    if not runs:
        return []
    clean = sum(t["ok"] for t in runs)
    needed = [t for t in runs if t["lookup_needed"]]
    looked = sum(t["lookup_before_submit"] for t in needed)
    calls = sum(t["model_calls"] for t in runs) / len(runs)
    return ["trajectory:",
            f"  clean paths               {clean}/{len(runs)}",
            f"  looked up before submit   {looked}/{len(needed)}" if needed else
            "  looked up before submit   n/a",
            f"  repeated tool calls       {sum(t['repeats'] for t in runs)}",
            f"  rejected submissions      {sum(t['rejected_submits'] for t in runs)}",
            f"  model calls per run       {calls:.1f}"]


def _trajectory(results) -> dict:
    runs = [r.trajectory for r in results if r.trajectory]
    needed = [t for t in runs if t["lookup_needed"]]
    return {"runs": len(runs), "clean": sum(t["ok"] for t in runs),
            "lookup_needed": len(needed),
            "looked_up": sum(t["lookup_before_submit"] for t in needed),
            "repeats": sum(t["repeats"] for t in runs),
            "rejected_submits": sum(t["rejected_submits"] for t in runs),
            "mean_model_calls": (sum(t["model_calls"] for t in runs) / len(runs)) if runs else None}


def _dimensions(results) -> dict:
    counts = total(r.dimensions for r in results if r.dimensions)
    return {"scores": counts.scores(), "counts": asdict(counts)}


def _by_category(results) -> dict:
    return {r.category: {"passed": r.passed, "total": r.total, "pass_rate": r.pass_rate}
            for r in rates_by_category(results)}


def summary_line(suite: SuiteResult) -> str:
    return format_summary(suite.passed, len(suite.results), suite.pass_rate, suite.failed,
                          suite.errored, suite.engine, suite.model)


def write_results(
    suite: SuiteResult, out_dir: Path, started: datetime, finished: datetime
) -> Path:
    """Writes ``<out_dir>/<YYYYmmdd-HHMMSS>-<engine>[-N].json`` and returns its path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = started.strftime("%Y%m%d-%H%M%S")
    path = out_dir / f"{stamp}-{suite.engine}.json"
    n = 1
    while path.exists():
        n += 1
        path = out_dir / f"{stamp}-{suite.engine}-{n}.json"
    payload = {
        "engine": suite.engine, "model": suite.model,
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": finished.isoformat(timespec="seconds"),
        "passed": suite.passed, "failed": suite.failed, "errored": suite.errored,
        "pass_rate": suite.pass_rate,
        "by_category": _by_category(suite.results),
        "dimensions": _dimensions(suite.results),
        "trajectory": _trajectory(suite.results),
        "results": [asdict(r) for r in suite.results],
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def research_summary_line(suite: ResearchSuiteResult) -> str:
    n = len(suite.results)
    return (f"pass {suite.count('pass')}/{n} ({suite.pass_rate:.0%}) · "
            f"mean check score {suite.mean_score:.0%} · fail {suite.count('fail')} · "
            f"error {suite.count('error')} · research · {suite.model}")


def write_research_results(suite: ResearchSuiteResult, out_dir: Path,
                           started: datetime, finished: datetime) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = started.strftime("%Y%m%d-%H%M%S")
    path = out_dir / f"{stamp}-research.json"
    n = 1
    while path.exists():
        n += 1
        path = out_dir / f"{stamp}-research-{n}.json"
    payload = {
        "engine": "research", "model": suite.model,
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": finished.isoformat(timespec="seconds"),
        "passed": suite.count("pass"), "failed": suite.count("fail"),
        "errored": suite.count("error"), "pass_rate": suite.pass_rate,
        "mean_score": suite.mean_score,
        "by_category": _by_category(suite.results),
        "dimensions": _dimensions(suite.results),
        "trajectory": _trajectory(suite.results),
        "results": [{**asdict(r), "score": r.score} for r in suite.results],
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path
