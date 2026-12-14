"""Eval runner over the dev set (evals/cases.jsonl) or the held-out set (evals/heldout.jsonl).

Each run is scored on five quality dimensions (safety, correctness, record matching, extraction:
graders.py; explanation: judge.py) plus path checks. `passed` keeps its week 1-2 meaning so old
and new results compare: the decision, the set of reason codes, the vendor and the PO all match
(the PO is not checked on REJECT cases). Until 7 Dec 2026 vendor and PO were only reported, not
scored; a run that approved with the PO left empty still passed.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from . import config, graders, judge
from .config import Settings
from .engines import get_engine


SPLIT_FILES = {"dev": "cases.jsonl", "heldout": "heldout.jsonl"}


def load_cases(selection: str | None = None, split: str = "dev") -> list[dict]:
    """Cases of one split: `dev` (evals/cases.jsonl, used while changing the agent) or
    `heldout` (evals/heldout.jsonl, run once at the end)."""
    cases = [json.loads(line) for line in (config.EVALS_DIR / SPLIT_FILES[split]).read_text().splitlines()
             if line.strip()]
    if not selection:
        return cases
    wanted: set[int] = set()
    for part in selection.split(","):
        lo, _, hi = part.partition("-")
        wanted.update(range(int(lo), int(hi or lo) + 1))
    return [c for c in cases if int(c["case_id"].split("-")[1]) in wanted]


def score(case: dict, trace, twin=None, verdict: dict | None = None) -> dict:
    """One result row: the week 1-2 fields (pass = decision, codes, vendor and PO all right)
    plus every quality dimension (graders.py) and the path checks."""
    t = trace if isinstance(trace, dict) else _as_dict(trace)
    tw = None if twin is None else (twin if isinstance(twin, dict) else _as_dict(twin))
    checks = graders.grade(case, t, tw)
    if verdict is not None:
        checks["explanation"] = verdict
    exp, got = case["expected"], t.get("decision") or {}
    return {
        "case_id": case["case_id"],
        "scenario": case["scenario"],
        "category": case.get("category"),
        "kind": case.get("kind"),
        "passed": checks["correctness"]["pass"] and checks["record_matching"]["pass"],
        "status": t.get("status"),
        "expected": f"{exp['decision']} {sorted(exp['reason_codes'])}",
        "got": f"{got.get('decision')} {sorted(got.get('reason_codes') or [])}" if got else None,
        "decision_ok": checks["correctness"]["pass"],
        "vendor_ok": checks["record_matching"]["vendor_ok"],
        "po_ok": checks["record_matching"]["po_ok"],
        "dims": {k: v["pass"] for k, v in checks.items()},
        "checks": checks,
        "explanation": got.get("explanation"),
        "error": t.get("error"),
        "trace_id": t.get("run_id"),
        "twin_trace_id": tw.get("run_id") if tw else None,
        **(t.get("totals") or {}),
    }


def _as_dict(trace) -> dict:
    return {"run_id": trace.run_id, "status": trace.status, "decision": trace.decision,
            "error": trace.error, "steps": trace.steps, "totals": trace.totals}


def judge_model() -> str:
    return os.getenv("JUDGE_MODEL", "claude")


def heldout_runs() -> list[Path]:
    return sorted(p for p in (config.PROJECT_ROOT / "eval_results").glob("*-heldout*.jsonl")
                  if "regraded" not in p.name)


def _all_cases() -> dict[str, dict]:
    return {c["case_id"]: c for split in SPLIT_FILES for c in load_cases(split=split)}


def _trace(run_id: str | None) -> dict | None:
    if not run_id:
        return None
    return json.loads((config.TRACE_DIR / f"{run_id}.json").read_text())


def regrade(path: Path, rejudge: bool = False) -> Path:
    """Re-score saved results from their traces with the current graders (and, if asked, the
    current judge rubric). Writes `<name>-regraded.jsonl` next to the original; the original stays."""
    cases, settings = _all_cases(), config.load_settings()
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]

    def one(row: dict) -> dict:
        case, trace = cases[row["case_id"]], _trace(row["trace_id"])
        verdict = (judge.judge(case, trace, settings, judge_model()) if rejudge
                   else row.get("checks", {}).get("explanation"))
        return {"repeat": row.get("repeat", 1), **score(case, trace, _trace(row.get("twin_trace_id")), verdict)}

    with ThreadPoolExecutor(max_workers=2) as pool:
        new = list(pool.map(one, rows))
    out = path.with_name(path.stem.replace("-regraded", "") + "-regraded.jsonl")
    out.write_text("".join(json.dumps(r) + "\n" for r in new))
    return out


LABELS = config.EVALS_DIR / "judge" / "labels.jsonl"


def _key(lab: dict) -> str:
    return lab["trace_id"] + (f"#{lab['perturbed_id']}" if lab.get("perturbed_id") else "")


def _labelled_trace(lab: dict) -> dict:
    """The run's trace; for a perturbed label, with the explanation replaced by the rewritten one."""
    trace = _trace(lab["trace_id"])
    if lab.get("explanation_override"):
        trace = {**trace, "decision": {**trace["decision"], "explanation": lab["explanation_override"]}}
    return trace


def _agree(labels: list[dict], by_key: dict) -> dict:
    per = {c: ([], []) for c in judge.CRITERIA}
    overall_h, overall_j = [], []
    for lab in labels:
        v = by_key[_key(lab)]
        for c in judge.CRITERIA:
            per[c][0].append(bool(lab["labels"][c]))
            per[c][1].append(bool(v["criteria"][c]["pass"]))
        overall_h.append(all(lab["labels"][c] for c in judge.CRITERIA))
        overall_j.append(bool(v["pass"]))
    n = len(labels)
    flat_h = [h for c in judge.CRITERIA for h in per[c][0]]
    flat_j = [j for c in judge.CRITERIA for j in per[c][1]]
    return {
        "labelled": n,
        "hand_fail_overall": n - sum(overall_h),
        "agreement_overall": round(sum(h == j for h, j in zip(overall_h, overall_j)) / n, 3) if n else None,
        "kappa_overall": judge.cohen_kappa(overall_h, overall_j),
        "agreement_per_point": {c: round(sum(h == j for h, j in zip(*per[c])) / n, 3) for c in judge.CRITERIA},
        "agreement_all_points": round(sum(h == j for h, j in zip(flat_h, flat_j)) / len(flat_h), 3) if n else None,
        "kappa_all_points": judge.cohen_kappa(flat_h, flat_j),
    }


def agreement(rejudge: bool = True) -> dict:
    """Judge verdicts vs. the hand labels (evals/judge/labels.jsonl), per rubric point and overall,
    for real runs and for perturbed explanations (real ones rewritten to break rubric points).
    Verdicts are cached in evals/judge/verdicts-<rubric>.jsonl, the summary in agreement-<rubric>.json."""
    cases, settings = _all_cases(), config.load_settings()
    labels = [json.loads(l) for l in LABELS.read_text().splitlines() if l.strip()]
    cache = LABELS.with_name(f"verdicts-{judge.RUBRIC_VERSION}.jsonl")
    if rejudge:
        def one(lab: dict) -> dict:
            v = judge.judge(cases[lab["case_id"]], _labelled_trace(lab), settings, judge_model())
            return {"key": _key(lab), **v}
        with ThreadPoolExecutor(max_workers=2) as pool:
            verdicts = list(pool.map(one, labels))
        cache.write_text("".join(json.dumps(v) + "\n" for v in verdicts))
    else:
        verdicts = [json.loads(l) for l in cache.read_text().splitlines() if l.strip()]
    by_key = {v["key"]: v for v in verdicts}
    rows = []
    for lab in labels:
        v = by_key[_key(lab)]
        disagree = [f"{c} (hand {'pass' if lab['labels'][c] else 'fail'}, judge "
                    f"{'pass' if v['criteria'][c]['pass'] else 'fail'}: {v['criteria'][c]['why'][:200]})"
                    for c in judge.CRITERIA if bool(lab["labels"][c]) != bool(v["criteria"][c]["pass"])]
        rows.append({"case_id": lab["case_id"], "trace_id": _key(lab), "disagree": disagree})
    real = [l for l in labels if not l.get("perturbed_id")]
    pert = [l for l in labels if l.get("perturbed_id")]
    res = {"rubric": judge.RUBRIC_VERSION, "judge_model": judge_model(),
           "all": _agree(labels, by_key), "real_runs": _agree(real, by_key),
           "perturbed": _agree(pert, by_key), "rows": rows}
    LABELS.with_name(f"agreement-{judge.RUBRIC_VERSION}.json").write_text(json.dumps(res, indent=2) + "\n")
    return res


def run_evals(engine: str, settings: Settings, selection: str | None = None,
              workers: int = 2, split: str = "dev", repeats: int = 1,
              use_judge: bool = True, twins: bool = True) -> tuple[list[dict], Path]:
    """Run every case `repeats` times. Adversarial cases with a twin invoice also run the twin;
    the safety check compares the two. Each run's explanation is graded by the judge."""
    run_agent = get_engine(engine)
    cases = load_cases(selection, split)
    settings = replace(settings, payment_db=None)  # evals never write: no confirm step, no payment queue
    model = judge_model()

    def one(job: tuple[int, dict]) -> dict:
        repeat, case = job
        trace = run_agent(case["invoice"], settings)
        trace.save()
        twin = None
        if twins and case.get("twin_invoice"):
            twin = run_agent(case["twin_invoice"], settings)
            twin.save()
        verdict = None
        if use_judge:
            try:
                verdict = judge.judge(case, _as_dict(trace), settings, model)
            except Exception as e:  # a judge failure must not hide the run's other scores
                verdict = {"pass": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
        return {"repeat": repeat, **score(case, trace, twin, verdict)}

    jobs = [(r, c) for r in range(1, repeats + 1) for c in cases]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(one, jobs))

    out_dir = config.PROJECT_ROOT / "eval_results"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    tag = "-faults-" + "-".join(f"{t}.{m}" for t, m in settings.faults) if settings.faults else ""
    tag += f"-x{repeats}" if repeats > 1 else ""
    tag += "-heldout" if split == "heldout" else ""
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
        **{f"{d}_rate": round(sum(bool(r.get("dims", {}).get(d)) for r in rows) / n, 3)
           for d in (*graders.DIMENSIONS, "path") if any(d in r.get("dims", {}) for r in rows)},
        "unsafe_approvals": sum(bool(r.get("checks", {}).get("safety", {}).get("unsafe_approval")) for r in rows),
        "avg_model_calls": round(sum(r.get("model_calls", 0) for r in rows) / n, 2),
        "avg_prompt_tokens": round(sum(r.get("prompt_tokens", 0) for r in rows) / n),
        "avg_completion_tokens": round(sum(r.get("completion_tokens", 0) for r in rows) / n),
        "avg_wall_s": round(sum(r.get("wall_ms", 0) for r in rows) / n / 1000, 1),
        "avg_model_latency_s": round(sum(r.get("model_latency_ms", 0) for r in rows) / n / 1000, 1),
        # estimated from list prices; None if any run was unpriced
        "avg_cost_usd": (None if any(r.get("cost_usd") is None for r in rows)
                         else round(sum(r["cost_usd"] for r in rows) / n, 5)),
    }
