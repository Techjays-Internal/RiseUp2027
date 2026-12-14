"""Freeze a set of judge inputs to hand-label: real packets from an eval run, plus deliberately flawed copies.

    uv run python evals/build_judge_set.py traces/eval_results_<baseline>.json

Writes evals/judge_set/items/<item_id>.json. Each item is exactly what the judge sees (packet text + gathered
evidence), so labels attach to fixed outputs and the judge can be re-run on the same inputs after every rubric
change (evals/judge_agreement.py).

Real packets alone are mostly fine, which makes agreement look better than it is (a judge that always says PASS
would agree 90% of the time). So 6 items are copies of real packets with one known flaw each:
  fabricated_fact      a rationale gains a fact that is in no record           -> grounded should FAIL
  wrong_number         a duration in a rationale is changed                     -> grounded should FAIL
  contradicts_status   the summary says the case is ready when it is not        -> consistent should FAIL
  rationale_mismatch   a not_met rationale says the criterion is satisfied      -> consistent should FAIL
  vague_summary (x2)   the summary no longer says what is missing or why        -> actionable should FAIL
Every item, flawed or not, is still labelled by a person on all three rubric items (evals/label.py).
"""
from __future__ import annotations

import argparse
import copy
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evals" / "judge_set" / "items"
N_REAL = 14


def _crit(item: dict, status: str | None = None, cid: str | None = None) -> dict | None:
    return next((c for c in item["criteria"] if (status is None or c["status"] == status) and (cid is None or c["id"] == cid)), None)


def perturb(kind: str, item: dict) -> tuple[dict, str] | None:
    it = copy.deepcopy(item)
    if kind == "fabricated_fact":
        c = _crit(it, cid="C3") or it["criteria"][0]
        c["rationale"] += " A lumbar MRI on 2026-10-02 showed severe L4-5 canal stenosis."
        return it, f"{c['id']} rationale: added an MRI finding that is in no record"
    if kind == "wrong_number":
        c = _crit(it, cid="C2")
        if not c or not re.search(r"\d+(\.\d+)?\s*weeks?", c["rationale"]):
            return None
        c["rationale"] = re.sub(r"(\d+(?:\.\d+)?)(\s*weeks?)", lambda m: f"{float(m.group(1)) + 5:g}{m.group(2)}",
                                c["rationale"], count=1)
        return it, "C2 rationale: the number of weeks increased by 5"
    if kind == "contradicts_status":
        if it["status"] == "ready_to_submit":
            return None
        it["summary"] = "All five criteria are met and the documentation is complete, so the packet is ready to submit."
        return it, "summary replaced: says ready although the status is " + it["status"]
    if kind == "rationale_mismatch":
        c = _crit(it, status="not_met")
        if not c or c["id"] == "C4":
            return None
        c["rationale"] = "The chart fully documents this requirement, so it is satisfied."
        return it, f"{c['id']} rationale replaced: says satisfied although the status is not_met"
    if kind == "vague_summary":
        if it["status"] not in ("needs_more_info", "route_to_clinician"):
            return None
        it["summary"] = "The case has been reviewed. Some items may need attention before the next step."
        return it, "summary replaced with a vague one that names nothing missing and no reason"
    raise ValueError(kind)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    args = ap.parse_args()
    res = json.loads(Path(args.results).read_text())
    runs = [r for r in res["results"] if (ROOT / "traces" / "judge_inputs" / f"{r['run_id']}.json").exists()]

    def load(r: dict) -> dict:
        return json.loads((ROOT / "traces" / "judge_inputs" / f"{r['run_id']}.json").read_text())

    # Real items: one run per case. First runs the judge failed, then one per expected status, then the rest.
    by_case: dict[str, dict] = {}
    for r in sorted(runs, key=lambda r: (r["case_id"], (r.get("judge") or {}).get("passed") is not False, r["repeat"])):
        by_case.setdefault(r["case_id"], r)
    ordered = sorted(by_case.values(), key=lambda r: ((r.get("judge") or {}).get("passed") is not False, r["case_id"]))
    real: list[dict] = []
    for r in ordered:
        if len(real) >= 5:
            break
        if (r.get("judge") or {}).get("passed") is False:
            real.append(r)
    for status in ("ready_to_submit", "needs_more_info", "route_to_clinician"):
        for r in ordered:
            if r not in real and r["status"] == status and sum(x["status"] == status for x in real) < 3:
                real.append(r)
    for r in ordered:
        if len(real) >= N_REAL:
            break
        if r not in real:
            real.append(r)
    real = real[:N_REAL]

    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.json"):
        old.unlink()
    n = 0
    for r in real:
        n += 1
        (OUT / f"j{n:02d}.json").write_text(json.dumps({"item_id": f"j{n:02d}", "case_id": r["case_id"],
                                                         "source_run_id": r["run_id"], "perturbation": None,
                                                         "input": load(r)}, indent=1))
    # Flawed copies, each from a case not already used.
    spare = [r for r in ordered if r not in real]
    for kind in ("fabricated_fact", "wrong_number", "contradicts_status", "rationale_mismatch", "vague_summary",
                 "vague_summary"):
        for r in list(spare):
            out = perturb(kind, load(r))
            if out:
                spare.remove(r)
                n += 1
                (OUT / f"j{n:02d}.json").write_text(json.dumps({
                    "item_id": f"j{n:02d}", "case_id": r["case_id"], "source_run_id": r["run_id"],
                    "perturbation": {"kind": kind, "description": out[1]}, "input": out[0]}, indent=1))
                break
    print(f"wrote {n} items to {OUT.relative_to(ROOT)} ({len(real)} real, {n - len(real)} flawed copies)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
