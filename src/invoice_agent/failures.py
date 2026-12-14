"""Failure report: read eval results + their traces and sort what went wrong into categories.

Categories (playbook, week 2): wrong_tool, bad_arguments, gave_up_early, looped, hallucinated;
plus wrong_decision (a clean run whose final answer is still wrong) and infra_error (the model
endpoint failed). A signal on a passing run is a near-miss (the harness caught or recovered it),
or "uncaught" when the decision passed but the vendor or PO it reports is wrong.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from . import config

CATEGORIES = ["wrong_tool", "bad_arguments", "gave_up_early", "looped", "hallucinated",
              "wrong_decision", "infra_error"]

# submit_decision refusals (tools.validate_decision) -> category
_DECISION_ERRORS = [
    ("not on the invoice", "hallucinated"),          # reported a figure that is not printed
    ("arithmetic is wrong", "hallucinated"),         # said the sums add up when they don't
    ("MATH_ERROR does not apply", "hallucinated"),   # said they don't add up when they do
]
_ARG_ERRORS = ("missing arguments", "unknown arguments", "not valid JSON", "must be a JSON object",
               "invalid arguments")


def signals(trace: dict) -> list[tuple[str, str]]:
    """(category, evidence) for everything in one trace that went wrong, recovered or not."""
    out: list[tuple[str, str]] = []
    seen: Counter = Counter()
    for s in trace["steps"]:
        step = s.get("step")
        if s["type"] == "retry":
            out.append(("infra_error", f"[{step}] {s.get('target')} retry {s.get('attempt')}: {s.get('error', '')[:70]}"))
            continue
        if s["type"] == "model_call":
            if s.get("error"):
                out.append(("infra_error", f"[{step}] model call failed: {s['error'][:80]}"))
                continue
            if not s.get("tool_calls"):
                what = ("answered in prose" if s.get("content") else
                        f"empty reply ({s.get('completion_tokens')} tokens generated, nothing returned)")
                out.append(("gave_up_early", f"[{step}] {what}, no tool call (nudged)"))
            for c in s.get("tool_calls") or []:
                if c.get("invalid"):
                    out.append(("bad_arguments", f"[{step}] {c.get('name')}: unparseable arguments"))
            continue
        if s["type"] == "guard" and s.get("guard") == "loop":
            out.append(("looped", f"[{step}] stopped: {s.get('error', '')[:80]}"))
            continue
        if s["type"] != "tool_call":   # context, budget guard, payment: not a tool call
            continue
        name, err = s.get("name"), s.get("error") or ""
        key = (name, _canon(s.get("arguments")))
        seen[key] += 1
        if seen[key] == 2 and name != "submit_decision":
            out.append(("looped", f"[{step}] {name} repeated with the same arguments"))
        if not err:
            continue
        if err.startswith("unknown tool"):
            out.append(("wrong_tool", f"[{step}] {err[:80]}"))
        elif any(e in err for e in _ARG_ERRORS):
            out.append(("bad_arguments", f"[{step}] {name}: {err[:80]}"))
        elif "This is a system fault" in err:
            out.append(("infra_error", f"[{step}] {err[:90]}"))
        elif name == "submit_decision":
            cat = next((c for k, c in _DECISION_ERRORS if k in err), "bad_arguments")
            out.append((cat, f"[{step}] decision refused: {err[:90]}"))
        # other tool errors (e.g. PO not found) are normal answers the model must handle
    if trace["status"] in ("max_steps_exceeded", "budget_exceeded") and not any(c == "looped" for c, _ in out):
        limit = "step limit" if trace["status"] == "max_steps_exceeded" else "run budget"
        out.append(("gave_up_early", f"hit the {limit} without a valid decision"))
    if trace["status"] == "error" and not any(c == "infra_error" for c, _ in out):
        out.append(("infra_error", trace.get("error") or "run error"))
    return out


def _canon(args: object) -> str:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return args
    return json.dumps(args, sort_keys=True)


def analyse(result_files: list[Path]) -> dict:
    runs = []
    for f in result_files:
        for row in (json.loads(l) for l in f.read_text().splitlines() if l.strip()):
            trace_path = config.TRACE_DIR / f"{row['trace_id']}.json"
            trace = json.loads(trace_path.read_text()) if trace_path.exists() else None
            sig = signals(trace) if trace else [("infra_error", "trace file missing")]
            if (not row.get("decision_ok", row["passed"]) and row["status"] == "completed"
                    and not any(c != "infra_error" for c, _ in sig)):
                sig.append(("wrong_decision", f"expected {row['expected']}, got {row['got']}"))
            # Passed on decision + codes, but the vendor or PO it reports is wrong: the eval did not catch it.
            silent = []
            if row.get("decision_ok", row["passed"]) and trace:
                got = trace.get("decision") or {}
                for field, ok in (("vendor_id", row.get("vendor_ok")), ("po_number", row.get("po_ok"))):
                    if not ok:
                        silent.append(("bad_arguments" if got.get(field) is None else "wrong_decision",
                                       f"decision passed but {field}={got.get(field)!r} (not scored by the eval)"))
            runs.append({**row, "file": f.name, "signals": sig + silent, "silent": bool(silent)})

    by_cat: dict[str, dict] = {c: {"failed": 0, "uncaught": 0, "near_miss": 0, "cases": set(), "examples": []}
                               for c in CATEGORIES}
    for r in runs:
        for cat in {c for c, _ in r["signals"]}:
            b = by_cat[cat]
            # "uncaught" only happens in results scored before vendor/PO counted (until 7 Dec)
            b["failed" if not r["passed"] else "uncaught" if r["silent"] else "near_miss"] += 1
            b["cases"].add(r["case_id"])
            if len(b["examples"]) < 4:
                ev = next(e for c, e in r["signals"] if c == cat)
                b["examples"].append(f"{r['case_id']} ({'FAIL' if not r['passed'] else 'pass'}) {ev}")

    per_case: dict[str, list[bool]] = defaultdict(list)
    for r in runs:
        per_case[r["case_id"]].append(r["passed"])
    costs = [r["cost_usd"] for r in runs if r.get("cost_usd") is not None]
    return {
        "files": [f.name for f in result_files],
        "runs": len(runs),
        "passed": sum(r["passed"] for r in runs),
        "clean_runs": sum(1 for r in runs if not r["signals"]),
        "categories": {c: {**v, "cases": sorted(v["cases"])} for c, v in by_cat.items()},
        "flaky_cases": {c: f"{sum(v)}/{len(v)}" for c, v in sorted(per_case.items()) if not all(v)},
        "model_calls": dict(sorted(Counter(r.get("model_calls") for r in runs).items())),
        "median_wall_s": round(median(r.get("wall_ms", 0) for r in runs) / 1000, 1) if runs else None,
        "avg_cost_usd": round(sum(costs) / len(costs), 5) if costs else None,
        "priced_runs": len(costs),
    }


def render(rep: dict) -> str:
    lines = [f"Failure report: {rep['runs']} invoice runs from {len(rep['files'])} eval file(s)",
             f"  passed {rep['passed']}/{rep['runs']} · clean (no signal at all) {rep['clean_runs']}/{rep['runs']}"
             f" · model calls {rep['model_calls']} · median wall {rep['median_wall_s']} s"
             + (f" · est. cost/run ${rep['avg_cost_usd']}" if rep["avg_cost_usd"] is not None else ""),
             "", "  failed = case failed · uncaught = passed, but vendor/PO in the decision is wrong"
             " · near-miss = passed, harness caught or recovered it",
             f"  {'category':<15}{'failed':>7}{'uncaught':>10}{'near-miss':>11}  cases"]
    for c, v in rep["categories"].items():
        lines.append(f"  {c:<15}{v['failed']:>7}{v['uncaught']:>10}{v['near_miss']:>11}  {', '.join(v['cases']) or '-'}")
    for c, v in rep["categories"].items():
        for ex in v["examples"]:
            lines.append(f"    {c}: {ex}")
    lines.append("  flaky cases (passed/runs): " + (", ".join(f"{k} {v}" for k, v in rep["flaky_cases"].items()) or "none"))
    return "\n".join(lines)
