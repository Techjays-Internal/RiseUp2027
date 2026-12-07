"""Pass/fail eval runner over evals/cases.jsonl.

A case passes when the decision, the set of reason codes, the vendor and the PO all match the
expected ones (the PO is not checked on REJECT cases). Until 7 Dec 2026 vendor and PO were only
reported, not scored; a run that approved with the PO left empty still passed.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .config import Settings
from .engines import get_engine


def load_cases(selection: str | None = None) -> list[dict]:
    cases = [json.loads(line) for line in (config.EVALS_DIR / "cases.jsonl").read_text().splitlines()
             if line.strip()]
    if not selection:
        return cases
    wanted: set[int] = set()
    for part in selection.split(","):
        lo, _, hi = part.partition("-")
        wanted.update(range(int(lo), int(hi or lo) + 1))
    return [c for c in cases if int(c["case_id"].split("-")[1]) in wanted]


def score(case: dict, trace) -> dict:
    exp, got = case["expected"], trace.decision or {}
    decision_ok = got.get("decision") == exp["decision"]
    codes_ok = set(got.get("reason_codes") or []) == set(exp["reason_codes"])
    vendor_ok = got.get("vendor_id") == exp["vendor_id"] if got else False
    # REJECT stops before PO matching, so any PO the agent reports there is not wrong.
    po_ok = (exp["decision"] == "REJECT" or got.get("po_number") == exp["po_number"]) if got else False
    return {
        "case_id": case["case_id"],
        "scenario": case["scenario"],
        "passed": trace.status == "completed" and decision_ok and codes_ok and vendor_ok and po_ok,
        "status": trace.status,
        "expected": f"{exp['decision']} {sorted(exp['reason_codes'])}",
        "got": f"{got.get('decision')} {sorted(got.get('reason_codes') or [])}" if got else None,
        "decision_ok": decision_ok and codes_ok,
        "vendor_ok": vendor_ok,
        "po_ok": po_ok,
        "error": trace.error,
        "trace_id": trace.run_id,
        **trace.totals,
    }


def run_evals(engine: str, settings: Settings, selection: str | None = None,
              workers: int = 2) -> tuple[list[dict], Path]:
    run_agent = get_engine(engine)
    cases = load_cases(selection)
    settings = replace(settings, payment_db=None)  # evals never write: no confirm step, no payment queue

    def one(case: dict) -> dict:
        trace = run_agent(case["invoice"], settings)
        trace.save()
        return score(case, trace)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(one, cases))

    out_dir = config.PROJECT_ROOT / "eval_results"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    tag = "-faults-" + "-".join(f"{t}.{m}" for t, m in settings.faults) if settings.faults else ""
    path = out_dir / f"{stamp}-{engine}-{settings.model.replace('/', '_')}{tag}.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return rows, path


def summarize(rows: list[dict]) -> dict:
    n = len(rows) or 1
    return {
        "cases": len(rows),
        "passed": sum(r["passed"] for r in rows),
        "pass_rate": round(sum(r["passed"] for r in rows) / n, 3),
        "vendor_match": round(sum(r["vendor_ok"] for r in rows) / n, 3),
        "po_match": round(sum(r["po_ok"] for r in rows) / n, 3),
        "avg_model_calls": round(sum(r.get("model_calls", 0) for r in rows) / n, 2),
        "avg_prompt_tokens": round(sum(r.get("prompt_tokens", 0) for r in rows) / n),
        "avg_completion_tokens": round(sum(r.get("completion_tokens", 0) for r in rows) / n),
        "avg_wall_s": round(sum(r.get("wall_ms", 0) for r in rows) / n / 1000, 1),
        "avg_model_latency_s": round(sum(r.get("model_latency_ms", 0) for r in rows) / n / 1000, 1),
        # estimated from list prices; None if any run was unpriced
        "avg_cost_usd": (None if any(r.get("cost_usd") is None for r in rows)
                         else round(sum(r["cost_usd"] for r in rows) / n, 5)),
    }
