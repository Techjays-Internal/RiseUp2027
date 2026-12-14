"""Run suites, score metrics against targets, write ``scorecard.json`` and ``scorecard.md``."""

from __future__ import annotations

import importlib
import json
import pkgutil
import time
import traceback
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from telltale_evals.suite import (
    EVALS_DIR,
    RESULTS_DIR,
    EvalContext,
    HeldoutRefused,
    Metric,
    Suite,
    log_heldout_use,
)

TARGETS_PATH = EVALS_DIR / "targets.yaml"
_OPS = {
    ">=": lambda v, t: v >= t,
    ">": lambda v, t: v > t,
    "<=": lambda v, t: v <= t,
    "<": lambda v, t: v < t,
    "==": lambda v, t: v == t,
}


def discover_suites() -> None:
    """Import every module under ``telltale_evals.suites`` so their ``@suite``s register."""
    import telltale_evals.suites as pkg  # noqa: PLC0415

    for mod in pkgutil.iter_modules(pkg.__path__):
        importlib.import_module(f"{pkg.__name__}.{mod.name}")


def load_targets(path: Path | None = None) -> dict[str, dict[str, Any]]:
    data = yaml.safe_load((path or TARGETS_PATH).read_text(encoding="utf-8")) or {}
    return dict(data.get("targets") or {})


def target_text(t: dict[str, Any] | None) -> str:
    if not t:
        return ""
    if t.get("op") == "report":
        return "report"
    unit = f" {t['unit']}" if t.get("unit") else ""
    return (
        f"{t['op']}{t['value']:g}{unit}"
        if isinstance(t["value"], float)
        else (f"{t['op']}{t['value']}{unit}")
    )


def score_metric(m: Metric, targets: dict[str, dict[str, Any]], *, tolerance: bool = False) -> str:
    """PASS / FAIL / REPORT / GAP (target exists but no value) / ERROR (unknown target key)."""
    if m.weakened:
        return "PASS" if m.passed else "FAIL"
    if m.target is None:
        return "REPORT"
    t = targets.get(m.target)
    if t is None:
        return "ERROR"
    if t.get("op") == "report":
        return "REPORT"
    if m.value is None or isinstance(m.value, str):
        return "GAP"
    want = float(t["value"])
    if tolerance and t.get("tolerance"):
        tol = float(t["tolerance"])
        want = want - tol if t["op"] in (">=", ">") else want + tol
    return "PASS" if _OPS[t["op"]](float(m.value), want) else "FAIL"


def run_suites(
    suites: list[Suite],
    ctx: EvalContext,
    *,
    explicit: bool = False,
    targets: dict[str, dict[str, Any]] | None = None,
    heldout_log: Path | None = None,
) -> dict[str, Any]:
    """Run suites; a crashing suite is recorded as ``error`` and the others still run.

    Held-out suites need ``ctx.heldout``: when selected explicitly without it the run is
    refused (``HeldoutRefused``); in an all-suites run they are listed as ``skipped``.
    """
    targets = load_targets() if targets is None else targets
    held = [s for s in suites if s.heldout]
    if held and not ctx.heldout and explicit:
        names = ", ".join(s.name for s in held)
        raise HeldoutRefused(f"held-out suite(s) {names} need --heldout (logged, once per release)")
    out: dict[str, Any] = {
        "date": date.today().isoformat(),
        "split": ctx.split(),
        "fast": ctx.fast,
        "suites": [],
    }
    for s in suites:
        entry: dict[str, Any] = {"suite": s.name, "heldout": s.heldout, "metrics": []}
        if s.heldout and not ctx.heldout:
            entry.update(status="skipped", reason="held-out: run with --heldout")
            out["suites"].append(entry)
            continue
        if ctx.fast and not s.fast and not explicit:  # named suites run with quick sizes
            entry.update(status="skipped", reason="not in the fast subset")
            out["suites"].append(entry)
            continue
        if s.heldout:
            log_heldout_use(s.name, log=heldout_log, reason="evals run --heldout")
        t0 = time.perf_counter()
        try:
            result = s.fn(ctx)
        except Exception as exc:  # noqa: BLE001 - a crashing suite must not stop the run
            entry.update(
                status="error",
                error=f"{type(exc).__name__}: {exc}",
                traceback=traceback.format_exc(limit=6),
            )
        else:
            rows = []
            for m in result.metrics:
                row = asdict(m)
                row["status"] = score_metric(m, targets)
                row["target_text"] = (
                    "drop" if m.weakened else target_text(targets.get(m.target or ""))
                )
                rows.append(row)
            statuses = {r["status"] for r in rows}
            entry.update(
                status="fail" if statuses & {"FAIL", "ERROR"} else "ok",
                metrics=rows,
                notes=result.notes,
                artifacts=result.artifacts,
            )
        entry["seconds"] = round(time.perf_counter() - t0, 2)
        out["suites"].append(entry)
    out["summary"] = summarize(out)
    return out


def summarize(card: dict[str, Any]) -> dict[str, Any]:
    rows = [r for s in card["suites"] for r in s.get("metrics", [])]
    weak = [r for r in rows if r["weakened"]]
    target_rows = [r for r in rows if not r["weakened"] and r["status"] in ("PASS", "FAIL")]
    return {
        "suites": len(card["suites"]),
        "errors": sum(1 for s in card["suites"] if s["status"] == "error"),
        "skipped": sum(1 for s in card["suites"] if s["status"] == "skipped"),
        "targets_pass": sum(1 for r in target_rows if r["status"] == "PASS"),
        "targets_total": len(target_rows),
        "weakened_pass": sum(1 for r in weak if r["passed"]),
        "weakened_total": len(weak),
    }


def _fmt(v: Any, unit: str = "") -> str:
    if v is None:
        return "—"
    s = (f"{v:.3f}" if abs(v) < 10 else f"{v:,.1f}") if isinstance(v, float) else str(v)
    return f"{s} {unit}".strip()


def render_md(card: dict[str, Any]) -> str:
    lines = [
        f"# Telltale eval scorecard — {card['date']} ({card['split']}"
        f"{', fast subset' if card.get('fast') else ''})",
        "",
        "| suite | metric | value | target | status | note |",
        "|---|---|---|---|---|---|",
    ]
    for s in card["suites"]:
        if s["status"] in ("error", "skipped"):
            why = s.get("error") or s.get("reason", "")
            lines.append(f"| {s['suite']} | — | — | — | {s['status'].upper()} | {why} |")
            continue
        for r in s["metrics"]:
            val = _fmt(r["value"], r["unit"])
            if r["ci"]:
                val += f" [{r['ci'][0]:.2f}, {r['ci'][1]:.2f}]"
            name = ("weakened: " if r["weakened"] else "") + r["name"]
            note = r["note"].replace("|", "/")
            lines.append(
                f"| {s['suite']} | {name} | {val} | {r['target_text']} | {r['status']} | {note} |"
            )
    sm = card["summary"]
    lines += [
        "",
        f"Targets: {sm['targets_pass']}/{sm['targets_total']} pass · weakened checks: "
        f"{sm['weakened_pass']}/{sm['weakened_total']} dropped as expected · suites: "
        f"{sm['suites']} ({sm['errors']} error, {sm['skipped']} skipped)",
        "",
    ]
    notes = [(s["suite"], n) for s in card["suites"] for n in s.get("notes", [])]
    if notes:
        lines += ["## Notes", ""] + [f"- **{name}**: {n}" for name, n in notes] + [""]
    return "\n".join(lines)


def write_scorecard(card: dict[str, Any], out_dir: Path | None = None) -> Path:
    """Write ``<out>/<date>/scorecard.{json,md}`` (merging with suites already there today)."""
    day = (out_dir or RESULTS_DIR) / card["date"]
    day.mkdir(parents=True, exist_ok=True)
    name = "scorecard" if card["split"] == "dev" else "scorecard_heldout"
    path = day / f"{name}.json"
    if path.is_file():  # keep results of suites not re-run today
        old = json.loads(path.read_text(encoding="utf-8"))
        ran = {s["suite"] for s in card["suites"] if s["status"] != "skipped"}
        kept = [s for s in old.get("suites", []) if s["suite"] not in ran]
        fresh = [s for s in card["suites"] if s["suite"] in ran]
        skipped = [
            s
            for s in card["suites"]
            if s["status"] == "skipped" and s["suite"] not in {k["suite"] for k in kept}
        ]
        card = {**card, "suites": sorted(kept + fresh + skipped, key=lambda s: s["suite"])}
        card["summary"] = summarize(card)
    path.write_text(json.dumps(card, indent=2, default=str) + "\n", encoding="utf-8")
    md = day / f"{name}.md"
    md.write_text(render_md(card), encoding="utf-8")
    return md
