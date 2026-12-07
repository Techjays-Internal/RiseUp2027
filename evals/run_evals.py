"""Run every case of a pack, compare with expected.json, print a table and write a report.

Usage: verdictiq eval --pack freight_ratecard [--llm mock]   (or python -m evals.run_evals)

Cases come from every suite of the pack (see adapters.facts_json.list_cases): "golden" (data/cases/freight)
and "qa" (data/cases/freight_qa, the independent QA suite). Rows are labelled "<suite folder>/<case>".
"""
from __future__ import annotations

import json
import statistics
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

from evals.categorize import CATEGORIES, categorize
from verdictiq.adapters.facts_json import list_cases, load_expected
from verdictiq.config import REPO_ROOT, get_settings
from verdictiq.graph import run_case
from verdictiq.llm import LLMUnavailable, make_llm
from verdictiq.models import Verdict
from verdictiq.rules.engine import load_pack_by_id
from verdictiq.trace import Tracer

REPORTS_DIR = REPO_ROOT / "evals" / "reports"
INNOCENT = {Verdict.PASS, Verdict.PASS_EXPLAINED}


def _rel(path: Path) -> str:
    """Repo-relative when inside the repo; absolute when VERDICTIQ_RUNS_DIR points elsewhere."""
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def run_evals(pack_id: str = "freight_ratecard", llm_mode: str | None = None, cases: list[str] | None = None,
              console: Console | None = None, write_report: bool = True, suite: str = "all",
              with_actions: bool = False) -> dict[str, Any]:
    """with_actions=True runs every case with actions=True on a throwaway checkpointer and register. It never
    resumes, so nothing is ever approved; each row gains action / action_ok and the summary action_accuracy."""
    if with_actions:
        from verdictiq.actions.hold import Register
        from verdictiq.graph import open_checkpointer
        with tempfile.TemporaryDirectory(prefix="verdictiq-eval-") as tmp:
            cp = open_checkpointer(Path(tmp) / "checkpoints.sqlite")
            try:
                return _run_evals(pack_id, llm_mode, cases, console, write_report, suite,
                                  {"actions": True, "checkpointer": cp, "register": Register(Path(tmp) / "register.jsonl")})
            finally:
                cp.conn.close()
    return _run_evals(pack_id, llm_mode, cases, console, write_report, suite, None)


def _run_evals(pack_id: str, llm_mode: str | None, cases: list[str] | None, console: Console | None,
               write_report: bool, suite: str, action_kw: dict[str, Any] | None) -> dict[str, Any]:
    console = console or Console()
    settings = get_settings(llm_mode)
    llm = make_llm(settings)
    if hasattr(llm, "ping"):
        llm.ping()  # raises LLMUnavailable with the friendly message
    pack = load_pack_by_id(pack_id)
    all_dirs = list_cases(pack_id, suite)
    selected = [d for d in all_dirs if not cases or d.name in cases or f"{d.parent.name}/{d.name}" in cases]
    if cases and not selected:
        raise ValueError(f"no matching cases: {', '.join(cases)} (suite '{suite}', pack '{pack_id}')")
    rows: list[dict[str, Any]] = []
    for case_dir in selected:
        expected = load_expected(case_dir)
        tracer = Tracer(run_id=f"eval-{datetime.now():%Y%m%d-%H%M%S}-{case_dir.name}")
        t0 = time.perf_counter()
        try:
            state = run_case(case_dir, pack, llm, tracer, **(action_kw or {}))
            actual, failed_rules, over, error = state["verdict"], state.get("failed_rules", []), state.get("overcharge", 0.0), None
            source = state.get("explanation_source")
            rec_kind = state["recommendation"].kind if state.get("recommendation") else None
            proposed = state.get("hold_proposal") is not None
        except LLMUnavailable:
            raise
        except Exception as exc:  # one broken case must not stop the run
            actual, failed_rules, over, error, source = None, [], 0.0, f"{type(exc).__name__}: {exc}", None
            rec_kind, proposed = None, None
        ms = (time.perf_counter() - t0) * 1000
        rows.append({
            "case_id": case_dir.name, "suite": case_dir.parent.name, "label": f"{case_dir.parent.name}/{case_dir.name}",
            "expected": expected.verdict.value if expected else None,
            "actual": actual.value if actual else "ERROR",
            "verdict_ok": bool(expected and actual == expected.verdict),
            "rules_ok": bool(expected and sorted(failed_rules) == sorted(expected.failed_rules)),
            "overcharge_ok": bool(expected and abs(over - expected.expected_overcharge) <= 1.0),
            "recommendation": rec_kind,
            "recommendation_ok": (rec_kind == expected.expected_recommendation_kind
                                  if expected and expected.expected_recommendation_kind else None),
            "failed_rules": failed_rules, "expected_failed_rules": expected.failed_rules if expected else [],
            "overcharge": over, "expected_overcharge": expected.expected_overcharge if expected else 0.0,
            "tokens": tracer.tokens, "llm_calls": tracer.llm_calls, "cost_usd": tracer.cost_usd,
            "latency_ms": round(ms, 1), "explanation_source": source, "error": error,
            "categories": categorize(tracer.events),
            "tool_errors": sum(e.kind == "tool_error" for e in tracer.events),
            "retries": sum(e.kind == "retry" for e in tracer.events),
            "trace": _rel(tracer.path) if tracer.path else None,
        })
        r = rows[-1]
        if action_kw:
            r["action"] = None if proposed is None else ("payment_hold" if proposed else None)
            # Scored only where expected.json states expected_action (null = no hold); older suites have no key.
            keyed = bool(expected and "expected_action" in expected.model_fields_set)
            r["action_ok"] = (proposed is not None and proposed == (expected.expected_action == "payment_hold")
                              if keyed else None)
        console.print(f"  {r['label']}: expected {r['expected']:<15} got {r['actual']:<15} "
                      f"{'[green]ok[/green]' if r['verdict_ok'] else '[red]FAIL[/red]'}  {r['latency_ms']:.0f} ms  {r['tokens']} tok")
    summary = summarize(rows)
    report = {"pack": pack_id, "suite": suite, "llm": llm.name, "model": settings.model if llm.name != "mock" else "mock",
              "timestamp": datetime.now().isoformat(timespec="seconds"), "summary": summary, "cases": rows}
    console.print(results_table(rows))
    console.print(summary_table(summary))
    if write_report:
        report["paths"] = write_reports(report)
        console.print(f"Report: {report['paths']['md']}")
    return report


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out = _metrics(rows)
    out["by_suite"] = {name: _suite_metrics([r for r in rows if r.get("suite") == name])
                       for name in dict.fromkeys(r.get("suite") for r in rows)}
    return out


def _suite_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows) or 1
    innocent = {v.value for v in INNOCENT}
    return {
        "cases": len(rows),
        "verdict_accuracy": round(sum(r["verdict_ok"] for r in rows) / n, 3),
        "failed_rules_accuracy": round(sum(r["rules_ok"] for r in rows) / n, 3),
        "overcharge_accuracy": round(sum(r["overcharge_ok"] for r in rows) / n, 3),
        "expected_mismatch": sum(r["expected"] == Verdict.MISMATCH.value for r in rows),
        "expected_innocent": sum(r["expected"] in innocent for r in rows),
        "errors": sum(1 for r in rows if r["error"]),
    }


def _rec_accuracy(rows: list[dict[str, Any]]) -> float | None:
    scored = [r for r in rows if r.get("recommendation_ok") is not None]
    return round(sum(r["recommendation_ok"] for r in scored) / len(scored), 3) if scored else None


def _scored_accuracy(rows: list[dict[str, Any]], key: str) -> float | None:
    scored = [r for r in rows if r.get(key) is not None]
    return round(sum(r[key] for r in scored) / len(scored), 3) if scored else None


def _metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows) or 1
    innocent = [r for r in rows if r["expected"] in {v.value for v in INNOCENT}]
    mismatches = [r for r in rows if r["expected"] == Verdict.MISMATCH.value]
    return {
        "cases": len(rows),
        "verdict_accuracy": round(sum(r["verdict_ok"] for r in rows) / n, 3),
        "failed_rules_accuracy": round(sum(r["rules_ok"] for r in rows) / n, 3),
        "overcharge_accuracy": round(sum(r["overcharge_ok"] for r in rows) / n, 3),
        "recommendation_accuracy": _rec_accuracy(rows),
        **({"action_accuracy": _scored_accuracy(rows, "action_ok"), "action_cases": sum(r.get("action_ok") is not None for r in rows)}
           if any("action_ok" in r for r in rows) else {}),
        "false_alarm_rate": round(sum(r["actual"] == "MISMATCH" for r in innocent) / (len(innocent) or 1), 3),
        "missed_mismatch_rate": round(sum(r["actual"] != "MISMATCH" for r in mismatches) / (len(mismatches) or 1), 3),
        "errors": sum(1 for r in rows if r["error"]),
        "avg_latency_ms": round(statistics.mean(r["latency_ms"] for r in rows), 1) if rows else 0,
        "p95_latency_ms": round(sorted(r["latency_ms"] for r in rows)[int(0.95 * (len(rows) - 1))], 1) if rows else 0,
        "avg_tokens": round(statistics.mean(r["tokens"] for r in rows), 1) if rows else 0,
        "total_llm_calls": sum(r["llm_calls"] for r in rows),
        "total_cost_usd_estimate": round(sum(r["cost_usd"] for r in rows), 4),
        "avg_cost_usd": round(statistics.mean(r["cost_usd"] for r in rows), 6) if rows else 0,
        "p95_cost_usd": round(sorted(r["cost_usd"] for r in rows)[int(0.95 * (len(rows) - 1))], 6) if rows else 0,
        "failure_categories": {c: n for c in CATEGORIES if (n := sum(c in r.get("categories", []) for r in rows))},
    }


def results_table(rows: list[dict[str, Any]]) -> Table:
    t = Table(title="VerdictIQ eval")
    for c in ("suite", "case", "expected", "actual", "ok", "rules", "overcharge", "LLM calls", "tokens", "ms"):
        t.add_column(c)
    for r in rows:
        t.add_row(r.get("suite", "-"), r.get("label", r["case_id"]), r["expected"] or "-", r["actual"], "[green]✓[/green]" if r["verdict_ok"] else "[red]✗[/red]",
                  ",".join(r["failed_rules"]) or "-", f"{r['overcharge']:.2f}", str(r["llm_calls"]), str(r["tokens"]),
                  f"{r['latency_ms']:.0f}")
    return t


def summary_table(s: dict[str, Any]) -> Table:
    t = Table(title="Summary", show_header=False)
    for k, v in s.items():
        if k == "by_suite":
            for name, m in v.items():
                t.add_row(f"{name}: verdict_accuracy", f"{m['verdict_accuracy']:.1%} of {m['cases']} "
                          f"({m['expected_mismatch']} expected MISMATCH, {m['expected_innocent']} innocent)")
            continue
        if k == "failure_categories":
            t.add_row(k, ", ".join(f"{c}={n}" for c, n in v.items()) or "none")
            continue
        t.add_row(k, f"{v:.1%}" if v is not None and k.endswith(("accuracy", "rate")) else str(v))
    return t


def write_reports(report: dict[str, Any]) -> dict[str, str]:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    stem = f"{datetime.now():%Y%m%d-%H%M%S}-{report['pack']}-{report.get('suite', 'all')}-{report['llm']}"
    jpath, mpath = REPORTS_DIR / f"{stem}.json", REPORTS_DIR / f"{stem}.md"
    jpath.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    s = report["summary"]
    lines = [f"# Eval report — {report['pack']} ({report['llm']}, model {report['model']})", "",
             f"Run at {report['timestamp']}. Suite: {report.get('suite', 'all')}.", "", "| metric | value |", "|---|---|"]
    lines += [f"| {k} | {f'{v:.1%}' if v is not None and k.endswith(('accuracy', 'rate')) else v} |"
              for k, v in s.items() if k not in ("by_suite", "failure_categories")]
    lines += ["", "## Failure categories", "", "| category | runs |", "|---|---|"]
    lines += [f"| {c} | {s['failure_categories'].get(c, 0)} |" for c in CATEGORIES]
    lines += ["", "## Per suite", "", "| suite | cases | verdict accuracy | failed-rules accuracy | "
              "overcharge accuracy | expected MISMATCH | expected innocent | errors |", "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {name} | {m['cases']} | {m['verdict_accuracy']:.1%} | {m['failed_rules_accuracy']:.1%} | "
              f"{m['overcharge_accuracy']:.1%} | {m['expected_mismatch']} | {m['expected_innocent']} | {m['errors']} |"
              for name, m in s.get("by_suite", {}).items()]
    lines += ["", "| suite | case | expected | actual | ok | failed rules | overcharge | LLM calls | tokens | ms |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    lines += [f"| {r.get('suite', '-')} | {r.get('label', r['case_id'])} | {r['expected']} | {r['actual']} | {'✓' if r['verdict_ok'] else '✗'} | "
              f"{','.join(r['failed_rules']) or '-'} | {r['overcharge']:.2f} | {r['llm_calls']} | {r['tokens']} | "
              f"{r['latency_ms']:.0f} |" for r in report["cases"]]
    mpath.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"json": str(jpath.relative_to(REPO_ROOT)), "md": str(mpath.relative_to(REPO_ROOT))}


if __name__ == "__main__":
    import sys
    run_evals(llm_mode=sys.argv[1] if len(sys.argv) > 1 else None)
