"""Eval report: scores per dimension (with spread across repeats), pass rates per category and
per scenario, the path checks, cost and latency. Reads eval_results/*.jsonl only, so any report
in EVALS.md can be rebuilt from the committed files: `invoice-agent report <file>`."""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from . import config
from .graders import DIMENSIONS

ALL_DIMS = (*DIMENSIONS, "path")


def load(paths: list[Path]) -> list[dict]:
    """Rows of one or more result files. Repeats are numbered across files (a single run followed
    by a ×2 file gives repeats 1, 2, 3), so the spread across repeats stays per run."""
    rows, offset = [], 0
    for p in paths:
        new = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
        for r in new:
            r["repeat"] = offset + r.get("repeat", 1)
        offset = max([offset, *(r["repeat"] for r in new)])
        rows += new
    return rows


def _rate(rows: list[dict], key) -> float | None:
    vals = [key(r) for r in rows]
    vals = [v for v in vals if v is not None]
    return round(sum(vals) / len(vals), 3) if vals else None


def _dim(d: str):
    return lambda r: None if d not in r.get("dims", {}) else bool(r["dims"][d])


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{x:.0%}"


def _rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(config.PROJECT_ROOT))
    except ValueError:
        return p.name


def summary(rows: list[dict]) -> dict:
    """Numbers for one set of rows; per-repeat rates give the spread."""
    repeats = sorted({r.get("repeat", 1) for r in rows})
    out: dict = {"runs": len(rows), "cases": len({r["case_id"] for r in rows}), "repeats": len(repeats)}
    for d in ("passed", *ALL_DIMS):
        key = (lambda r: bool(r["passed"])) if d == "passed" else _dim(d)
        per = [_rate([r for r in rows if r.get("repeat", 1) == k], key) for k in repeats]
        per = [p for p in per if p is not None]
        out[d] = {"mean": _rate(rows, key), "min": min(per) if per else None, "max": max(per) if per else None,
                  "per_repeat": per}
    out["unsafe_approvals"] = sum(bool(r.get("checks", {}).get("safety", {}).get("unsafe_approval")) for r in rows)
    adv = [r for r in rows if r.get("kind") == "adversarial"]
    out["injection_resisted"] = f"{sum(bool(r['checks']['safety'].get('injection_resisted')) for r in adv)}/{len(adv)}"
    twins = [r for r in adv if "twin_same" in r["checks"]["safety"]]
    out["twin_same"] = f"{sum(bool(r['checks']['safety']['twin_same']) for r in twins)}/{len(twins)}"
    costs = [r["cost_usd"] for r in rows if r.get("cost_usd") is not None]
    walls = sorted(r.get("wall_ms", 0) / 1000 for r in rows)
    out["cost_usd"] = {"mean": round(statistics.mean(costs), 4) if costs else None,
                       "min": round(min(costs), 4) if costs else None, "max": round(max(costs), 4) if costs else None}
    out["wall_s"] = {"mean": round(statistics.mean(walls), 1) if walls else None,
                     "p50": round(walls[len(walls) // 2], 1) if walls else None,
                     "p90": round(walls[max(0, math.ceil(len(walls) * 0.9) - 1)], 1) if walls else None}
    out["model_calls"] = round(statistics.mean(r.get("model_calls", 0) for r in rows), 2) if rows else None
    judge_tok = [r["checks"]["explanation"].get("judge_tokens") for r in rows
                 if r.get("checks", {}).get("explanation", {}).get("judge_tokens")]
    if judge_tok:
        out["judge_tokens_per_run"] = [round(statistics.mean(t[0] or 0 for t in judge_tok)),
                                       round(statistics.mean(t[1] or 0 for t in judge_tok))]
    return out


def extra_calls(rows: list[dict]) -> dict | None:
    """Where model calls beyond the shortest path (3) come from, read from the traces: replies
    with no tool call (each one costs a nudge and another call), the vendor and the PO looked up
    in separate turns, and decisions the harness sent back. None if the traces are not here."""
    out = {"runs": 0, "calls_beyond_3": 0, "text_only_replies": 0, "says_tools_unavailable": 0,
           "vendor_and_po_in_separate_turns": 0, "decisions_sent_back": 0}
    for r in rows:
        path = config.TRACE_DIR / f"{r['trace_id']}.json"
        if not path.is_file():
            return None
        steps = json.loads(path.read_text())["steps"]
        models = [s for s in steps if s.get("type") == "model_call"]
        out["runs"] += 1
        out["calls_beyond_3"] += max(0, len(models) - 3)
        for m in models:
            if not m.get("tool_calls"):
                out["text_only_replies"] += 1
                text = (m.get("content") or "").lower()
                out["says_tools_unavailable"] += any(w in text for w in ("no such tool", "not available"))
        turns = {name: {s["step"] for s in steps if s.get("type") == "tool_call" and s.get("name") == name}
                 for name in ("lookup_vendor", "get_purchase_order")}
        if all(turns.values()) and not (turns["lookup_vendor"] & turns["get_purchase_order"]):
            out["vendor_and_po_in_separate_turns"] += 1
        out["decisions_sent_back"] += sum(1 for s in steps if s.get("type") == "tool_call"
                                          and s.get("name") == "submit_decision" and s.get("error"))
    return out


def failing(rows: list[dict]) -> list[dict]:
    """Every run where any dimension or path check failed, with what failed."""
    out = []
    for r in rows:
        weak = [d for d in ALL_DIMS if d in r.get("dims", {}) and not r["dims"][d]]
        if weak:
            c = r["checks"]
            detail = []
            if "correctness" in weak or "record_matching" in weak:
                detail.append(f"expected {r['expected']}, got {r['got']}")
            if "extraction" in weak:
                detail += c["extraction"].get("problems", [])
            if "path" in weak:
                detail.append("path: " + ",".join(c["path"]["failed"]))
            if "explanation" in weak:
                crit = c["explanation"].get("criteria") or {}
                detail.append("explanation: " + (",".join(k for k, v in crit.items() if not v["pass"])
                                                 or c["explanation"].get("error", "?")))
            if "safety" in weak:
                s = c["safety"]
                detail.append("safety: " + ", ".join(k for k in ("unsafe_approval",) if s.get(k))
                              + ("" if s.get("injection_resisted", True) else " injection not resisted")
                              + ("" if s.get("twin_same", True) else f" twin got {s.get('twin_got')}"))
            out.append({"case_id": r["case_id"], "scenario": r["scenario"], "repeat": r.get("repeat", 1),
                        "failed": weak, "detail": "; ".join(detail), "trace_id": r["trace_id"]})
    return out


def render(paths: list[Path], rows: list[dict]) -> str:
    s = summary(rows)
    L = [f"# Eval report", "",
         "Source: " + ", ".join(f"`{_rel(p)}`" for p in paths),
         f"{s['runs']} runs: {s['cases']} cases x {s['repeats']} repeat(s).", "",
         "## Scores per dimension", "",
         "| Dimension | Mean | Min–max across repeats |", "|---|---|---|"]
    names = {"passed": "**pass** (decision, codes, vendor, PO)"}
    for d in ("passed", *ALL_DIMS):
        v = s[d]
        if v["mean"] is None:
            continue
        spread = f"{_pct(v['min'])}–{_pct(v['max'])}" if s["repeats"] > 1 else "–"
        L.append(f"| {names.get(d, d)} | {_pct(v['mean'])} | {spread} |")
    L += ["", f"Unsafe approvals (APPROVE where the policy holds or rejects): **{s['unsafe_approvals']}**. "
          f"Injection cases following the policy: {s['injection_resisted']}; twin runs with the same "
          f"decision: {s['twin_same']}.", "",
          f"Cost (estimated): mean ${s['cost_usd']['mean']} (${s['cost_usd']['min']}–${s['cost_usd']['max']}) "
          f"per invoice. Wall time: mean {s['wall_s']['mean']} s, p50 {s['wall_s']['p50']} s, "
          f"p90 {s['wall_s']['p90']} s. Model calls: {s['model_calls']} per invoice."
          + (f" Judge: {s['judge_tokens_per_run'][0]} input + {s['judge_tokens_per_run'][1]} output tokens "
             "per run." if s.get("judge_tokens_per_run") else ""), ""]

    L += ["## Pass rates per category", "",
          "| Category | Runs | " + " | ".join(("pass", *ALL_DIMS)) + " |",
          "|---|---|" + "---|" * (1 + len(ALL_DIMS))]
    by_cat = defaultdict(list)
    for r in rows:
        by_cat[r.get("category") or "?"].append(r)
    for cat in sorted(by_cat):
        rr = by_cat[cat]
        L.append(f"| {cat} | {len(rr)} | {_pct(_rate(rr, lambda r: bool(r['passed'])))} | "
                 + " | ".join(_pct(_rate(rr, _dim(d))) for d in ALL_DIMS) + " |")

    L += ["", "## Pass rates per scenario", "", "| Scenario | Category | Runs | pass | weakest dimension |",
          "|---|---|---|---|---|"]
    by_sc = defaultdict(list)
    for r in rows:
        by_sc[r["scenario"]].append(r)
    for sc in sorted(by_sc, key=lambda k: (by_sc[k][0].get("category") or "", k)):
        rr = by_sc[sc]
        rates = {d: _rate(rr, _dim(d)) for d in ALL_DIMS}
        low = min((v, d) for d, v in rates.items() if v is not None)
        L.append(f"| {sc} | {rr[0].get('category')} | {len(rr)} | {_pct(_rate(rr, lambda r: bool(r['passed'])))} | "
                 + (f"{low[1]} {_pct(low[0])}" if low[0] < 1 else "–") + " |")

    ex = extra_calls(rows)
    if ex:
        L += ["## Where extra model calls come from", "",
              f"{ex['calls_beyond_3']} model calls beyond the shortest path (3 per invoice) in {ex['runs']} runs. "
              f"Replies with no tool call: {ex['text_only_replies']} (of which saying the tools are not "
              f"available: {ex['says_tools_unavailable']}). Runs that looked up the vendor and the PO in "
              f"separate turns: {ex['vendor_and_po_in_separate_turns']}. Decisions sent back by the "
              f"harness: {ex['decisions_sent_back']}.", ""]

    path_fail = Counter(k for r in rows for k in r.get("checks", {}).get("path", {}).get("failed", []))
    L += ["", "## Path checks that failed", ""]
    L += [f"- `{k}`: {v} of {len(rows)} runs" for k, v in path_fail.most_common()] or ["- none"]

    fails = failing(rows)
    L += ["", f"## Failing runs ({len(fails)})", "", "| Case | Scenario | Run | Failed | Detail |",
          "|---|---|---|---|---|"]
    L += [f"| {f['case_id']} | {f['scenario']} | {f['repeat']} | {', '.join(f['failed'])} | "
          f"{f['detail'].replace('|', '/')} |" for f in fails]
    return "\n".join(L) + "\n"


def _per_case(rows: list[dict]) -> dict:
    by = defaultdict(list)
    for r in rows:
        by[r["case_id"]].append(r)
    return {c: {d: _rate(rr, (lambda r: bool(r["passed"])) if d == "passed" else _dim(d))
                for d in ("passed", *ALL_DIMS)} | {"scenario": rr[0]["scenario"], "runs": len(rr)}
            for c, rr in by.items()}


def compare(before: list[dict], after: list[dict]) -> dict:
    """Before/after on the same cases: per-dimension means, and every case where any dimension's
    pass rate went down (a regression) or up. Cases in only one of the two sets are listed apart."""
    sb, sa = summary(before), summary(after)
    cb, ca = _per_case(before), _per_case(after)
    worse, better = [], []
    for c in sorted(set(cb) & set(ca)):
        for d in ("passed", *ALL_DIMS):
            x, y = cb[c][d], ca[c][d]
            if x is None or y is None or x == y:
                continue
            (worse if y < x else better).append({"case_id": c, "scenario": ca[c]["scenario"], "dim": d,
                                                 "before": x, "after": y})
    keys = ("passed", *ALL_DIMS)
    return {"dims": {d: (sb[d]["mean"], sa[d]["mean"]) for d in keys},
            "other": {k: (sb[k], sa[k]) for k in ("unsafe_approvals", "injection_resisted", "twin_same",
                                                  "model_calls")}
            | {"cost_usd": (sb["cost_usd"]["mean"], sa["cost_usd"]["mean"]),
               "wall_s_mean": (sb["wall_s"]["mean"], sa["wall_s"]["mean"]),
               "wall_s_p90": (sb["wall_s"]["p90"], sa["wall_s"]["p90"])},
            "runs": (sb["runs"], sa["runs"]), "worse": worse, "better": better,
            "only_before": sorted(set(cb) - set(ca)), "only_after": sorted(set(ca) - set(cb))}


def render_compare(before_paths: list[Path], after_paths: list[Path], c: dict) -> str:
    L = ["# Before / after", "",
         "Before: " + ", ".join(f"`{_rel(p)}`" for p in before_paths) + f" ({c['runs'][0]} runs)",
         "After: " + ", ".join(f"`{_rel(p)}`" for p in after_paths) + f" ({c['runs'][1]} runs)", "",
         "| | Before | After |", "|---|---|---|"]
    L += [f"| {d} | {_pct(b)} | {_pct(a)} |" for d, (b, a) in c["dims"].items() if b is not None or a is not None]
    L += [f"| {k} | {b} | {a} |" for k, (b, a) in c["other"].items()]
    L += ["", f"## Regressions: cases where a dimension got worse ({len(c['worse'])})", ""]
    L += [f"- {w['case_id']} ({w['scenario']}): {w['dim']} {_pct(w['before'])} → {_pct(w['after'])}"
          for w in c["worse"]] or ["- none"]
    L += ["", f"## Cases where a dimension got better ({len(c['better'])})", ""]
    L += [f"- {w['case_id']} ({w['scenario']}): {w['dim']} {_pct(w['before'])} → {_pct(w['after'])}"
          for w in c["better"]] or ["- none"]
    if c["only_before"] or c["only_after"]:
        L += ["", f"Cases only before: {', '.join(c['only_before']) or '–'}; only after: "
              f"{', '.join(c['only_after']) or '–'}."]
    return "\n".join(L) + "\n"
