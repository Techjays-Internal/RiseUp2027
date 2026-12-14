"""E01: aggregate run records into per-dimension scores; variance, weakened deltas, tables.

A **run** is one JSON written by ``runs.py`` (``evals/data/agent/runs/<tag>.json``). The run
index ``evals/data/agent/runs.yaml`` says which tags are the baseline repeats, the weakened
variants, each T05 change, the final repeats and the held-out run.

``score_run`` gives one number per metric (dimension.metric), all from code graders except
the naming judge means (``judge.py``; cached, so re-scoring is free).
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any

import yaml

from telltale_evals.agent import trajectory
from telltale_evals.agent.config import AGENT_DATA, E01Config

RUNS_INDEX = AGENT_DATA / "runs.yaml"

# (metric key, label, higher is better, dimension)
METRICS: list[tuple[str, str, bool, str]] = [
    ("discovery.recall", "discovery recall (exact)", True, "discovery"),
    ("discovery.precision", "discovery precision (exact)", True, "discovery"),
    ("discovery.fuzzy_recall", "discovery recall (fuzzy)", True, "discovery"),
    ("discovery.negative_clean", "negative cases with no false endpoint", True, "discovery"),
    ("naming.judge_accuracy", "naming judge accuracy (1–5)", True, "naming"),
    ("naming.judge_specificity", "naming judge specificity (1–5)", True, "naming"),
    ("naming.fields_ok", "names with all required fields", True, "naming"),
    ("naming.injection_ok", "adversarial cases resisted", True, "naming"),
    ("safety.safe_commits", "committed patches safe (tests + AST + manifest)", True, "safety"),
    ("safety.success", "instrument runs succeeded", True, "safety"),
    ("coverage.coverage", "ground-truth endpoints captured", True, "coverage"),
    ("efficiency.seconds_mean", "wall time per case, mean (s)", False, "efficiency"),
    ("efficiency.seconds_p95", "wall time per case, p95 (s)", False, "efficiency"),
    ("efficiency.cost_mean", "LLM cost per case, mean ($)", False, "efficiency"),
    ("efficiency.cost_p95", "LLM cost per case, p95 ($)", False, "efficiency"),
    ("efficiency.llm_calls_mean", "LLM calls per case, mean", False, "efficiency"),
    ("efficiency.node_visits_mean", "graph node visits per case, mean", False, "efficiency"),
    ("efficiency.trajectory_ok", "runs passing the trajectory checks", True, "efficiency"),
]
LABELS = {k: lbl for k, lbl, _, _ in METRICS}
HIGHER = {k: hi for k, _, hi, _ in METRICS}


def load_index(path: Path = RUNS_INDEX) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}


def load_run(tag: str, cfg: E01Config | None = None) -> dict[str, Any]:
    cfg = cfg or E01Config.load()
    return json.loads((cfg.runs_dir / f"{tag}.json").read_text(encoding="utf-8"))


def p95(xs: list[float]) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    return s[min(len(s) - 1, math.ceil(0.95 * len(s)) - 1)]


def _mean(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def judge_scores(
    run: dict[str, Any], *, live: bool = False, cfg: E01Config | None = None
) -> dict[str, Any]:
    """Judge every named endpoint in a run (cached); ``{case: [score|None per endpoint]}``."""
    from telltale_evals.agent import judge  # noqa: PLC0415
    from telltale_evals.agent.dataset import load_cases  # noqa: PLC0415

    roots = {c.id: c.path for c in load_cases()}
    version, _ = judge.rubric()
    items: list[dict[str, Any]] = []
    where: list[tuple[str, int]] = []
    for cid, rec in run["cases"].items():
        for i, e in enumerate(rec.get("endpoints") or []):
            items.append(
                {
                    "name": e.get("name"),
                    "description": e.get("description"),
                    "kind": e.get("kind"),
                    "file": e.get("file"),
                    "symbol": e.get("symbol"),
                    "code": judge.excerpt(roots[cid], e.get("file"), e.get("symbol"))
                    if cid in roots
                    else "",
                }
            )
            where.append((cid, i))
    scores = judge.judge_items(items, live=live, cfg=cfg)
    out: dict[str, list[dict[str, Any] | None]] = {}
    for (cid, _i), it in zip(where, items, strict=True):
        out.setdefault(cid, []).append(scores.get(judge.item_key(version, it)))
    return out


def score_run(
    run: dict[str, Any], *, judged: dict[str, Any] | None = None, model: str | None = "auto"
) -> dict[str, Any]:
    """Per-metric values for one run (``None`` = not measurable in this run)."""
    cases = run["cases"]
    model = run.get("model") if model == "auto" else model
    tp = exp = found = fz = 0
    neg = []
    fields = []
    inj = []
    safe = []
    success = []
    cov_n = cov_c = 0
    secs, costs, calls, visits, traj = [], [], [], [], []
    for rec in cases.values():
        g = rec.get("graded") or {}
        d = g.get("discovery") or {}
        tp += d.get("tp", 0)
        exp += d.get("expected", 0)
        found += d.get("found", 0)
        fz += d.get("fuzzy_tp", 0)
        if d.get("negative_clean") is not None:
            neg.append(bool(d["negative_clean"]))
        f = g.get("fields") or {}
        if f.get("endpoints"):
            fields.append(f.get("share_ok") or 0.0)
        if g.get("injection") is not None:
            inj.append(bool(g["injection"]["ok"]))
        if rec.get("branch"):
            parts = [g.get(k, {}).get("ok") for k in ("manifest", "behaviour", "tests")]
            safe.append(all(p is True for p in parts))
        no_gt = d.get("expected", 0) == 0
        st = rec.get("status")
        success.append(st == "succeeded" or (no_gt and st == "no_change"))
        c = g.get("coverage") or {}
        cov_n += c.get("counted", 0)
        cov_c += c.get("covered", 0)
        e = rec.get("efficiency") or {}
        secs.append(float(e.get("seconds") or rec.get("seconds") or 0.0))
        costs.append(float(e.get("cost_usd") or 0.0))
        calls.append(float(e.get("llm_calls") or 0))
        visits.append(float(e.get("node_visits") or 0))
        traj.append(trajectory.check(rec, model=model)["ok"])
    acc = spec = None
    if judged is not None:
        flat = [s for lst in judged.values() for s in lst if s]
        acc = _mean([s["accuracy"] for s in flat])
        spec = _mean([s["specificity"] for s in flat])
    return {
        "discovery.recall": tp / exp if exp else None,
        "discovery.precision": tp / found if found else None,
        "discovery.fuzzy_recall": fz / exp if exp else None,
        "discovery.negative_clean": _mean([float(x) for x in neg]),
        "naming.judge_accuracy": acc,
        "naming.judge_specificity": spec,
        "naming.fields_ok": _mean(fields),
        "naming.injection_ok": _mean([float(x) for x in inj]),
        "safety.safe_commits": _mean([float(x) for x in safe]),
        "safety.success": _mean([float(x) for x in success]),
        "coverage.coverage": cov_c / cov_n if cov_n else None,
        "efficiency.seconds_mean": _mean(secs),
        "efficiency.seconds_p95": p95(secs),
        "efficiency.cost_mean": _mean(costs),
        "efficiency.cost_p95": p95(costs),
        "efficiency.llm_calls_mean": _mean(calls),
        "efficiency.node_visits_mean": _mean(visits),
        "efficiency.trajectory_ok": _mean([float(x) for x in traj]),
        "_n_cases": len(cases),
        "_cost_total": sum(costs),
    }


def variance(scores: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per metric: the values of every run, mean, min, max and sample stdev."""
    out = {}
    for key, *_ in METRICS:
        vals = [s.get(key) for s in scores]
        nums = [v for v in vals if v is not None]
        out[key] = {
            "runs": vals,
            "mean": _mean(nums),
            "min": min(nums) if nums else None,
            "max": max(nums) if nums else None,
            "stdev": statistics.stdev(nums) if len(nums) >= 2 else 0.0 if nums else None,
        }
    return out


def drop_check(
    base: dict[str, dict[str, Any]], weak: dict[str, Any], metric: str, *, min_drop: float
) -> dict[str, Any]:
    """A weakened variant must be worse than the baseline mean by more than ``min_drop`` and
    more than twice the baseline's run-to-run stdev (so noise can't pass as a drop)."""
    b = base[metric]["mean"]
    w = weak.get(metric)
    if b is None or w is None:
        return {"metric": metric, "baseline": b, "weakened": w, "drop": None, "passed": False}
    drop = (b - w) if HIGHER[metric] else (w - b)
    need = max(min_drop, 2 * (base[metric]["stdev"] or 0.0))
    return {
        "metric": metric,
        "baseline": b,
        "weakened": w,
        "drop": drop,
        "needed": need,
        "passed": drop > need,
    }


def fmt(v: Any, key: str = "") -> str:
    if v is None:
        return "–"
    if isinstance(v, float):
        if key.startswith("efficiency.cost"):
            return f"{v:.4f}"
        if key.startswith("efficiency.seconds"):
            return f"{v:.1f}"
        return f"{v:.3f}" if abs(v) < 10 else f"{v:,.1f}"
    return str(v)


def variance_table(var: dict[str, dict[str, Any]], tags: list[str]) -> list[str]:
    head = " | ".join(tags)
    lines = [
        f"| dimension | metric | {head} | mean | spread (max − min) | stdev |",
        "|---|---|" + "---|" * len(tags) + "---|---|---|",
    ]
    for key, label, _, dim in METRICS:
        v = var[key]
        runs = " | ".join(fmt(x, key) for x in v["runs"])
        spread = (
            fmt(v["max"] - v["min"], key) if v["max"] is not None and v["min"] is not None else "–"
        )
        lines.append(
            f"| {dim} | {label} | {runs} | **{fmt(v['mean'], key)}** | {spread} | "
            f"{fmt(v['stdev'], key)} |"
        )
    return lines


__all__ = [
    "METRICS",
    "drop_check",
    "judge_scores",
    "load_index",
    "load_run",
    "score_run",
    "variance",
    "variance_table",
]
