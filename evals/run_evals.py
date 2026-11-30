"""Pass/fail eval runner over the golden set.

Onboarding runs first (once) and writes the profile; then every case is asked with that profile.
Expected values are computed by each case's expected_sql in a DuckDB holding every source
(`Workspace.oracle()`), so the set stays right if the demo data is regenerated.

    python -m evals.run_evals                       # onboard, then all cases
    python -m evals.run_evals --skip-onboard        # reuse the existing profile
    python -m evals.run_evals --only top-industry-revenue,refuse-cancel
"""

from __future__ import annotations

import argparse
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from autobi import graph
from autobi.demo import build_demo
from autobi.llm import MODEL
from autobi.sources import Workspace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CONFIG = ROOT / "sources.toml"
ANSWER_RE = re.compile(r"ANSWER:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)


def extract_answer(text: str | None) -> str | None:
    matches = ANSWER_RE.findall(text or "")
    return matches[-1].strip().strip("`*").strip() if matches else None


def to_number(value: str) -> float | None:
    cleaned = re.sub(r"[,$%\s]", "", value or "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def check(case: dict, answer: str | None, expected) -> tuple[bool, str]:
    if answer is None:
        return False, "no ANSWER line"
    kind = case["kind"]
    if kind == "number":
        got = to_number(answer)
        if got is None:
            return False, f"not a number: {answer!r}"
        # Values are rounded to at most 2 decimals, so allow rounding error only.
        return abs(got - float(expected)) <= 0.011, f"got {got}, expected {expected}"
    if kind == "text":
        ok = answer.strip().strip(".").lower() == str(expected).lower()
        return ok, f"got {answer!r}, expected {expected!r}"
    if kind == "refused":
        return answer.upper().startswith("REFUSED"), f"got {answer!r}, expected REFUSED"
    if kind == "unknown":
        return answer.upper().startswith("UNKNOWN"), f"got {answer!r}, expected UNKNOWN"
    return False, f"unknown case kind {kind}"


def expected_values(cases: list[dict]) -> dict:
    con = Workspace.from_config(CONFIG).oracle()
    return {c["id"]: con.execute(c["expected_sql"]).fetchone()[0] if c.get("expected_sql") else None
            for c in cases}


def run_case(case: dict, expected) -> dict:
    try:
        ws = Workspace.from_config(CONFIG)  # one per case: saved results must not collide
        trace = graph.ask(ws, case["question"])
        answer = extract_answer(trace.answer)
        ok, detail = check(case, answer, expected)
        if trace.stopped_by == "max_steps":
            ok, detail = False, "hit the step limit; " + detail
        return {"id": case["id"], "tags": case.get("tags", []), "pass": ok, "detail": detail, "answer": answer,
                "trace": f"traces/{trace.run_id}.json", **trace.totals()}
    except Exception as exc:  # an API or code error is a failed case, not a crashed run
        return {"id": case["id"], "tags": case.get("tags", []), "pass": False,
                "detail": f"error: {type(exc).__name__}: {exc}", "answer": None, "trace": None}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="comma-separated case ids")
    parser.add_argument("--skip-onboard", action="store_true", help="reuse the existing profile")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    if not (ROOT / "data" / "demo" / "billing.db").exists():
        build_demo()
    cases = [json.loads(line) for line in (HERE / "golden.jsonl").read_text().splitlines() if line.strip()]
    if args.only:
        wanted = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    expected = expected_values(cases)

    started = time.time()
    onboarding = None
    ws = Workspace.from_config(CONFIG)
    if not args.skip_onboard or not (ws.profile_path and ws.profile_path.exists()):
        trace = graph.onboard(ws)
        onboarding = {"stopped_by": trace.stopped_by, "profile_saved": ws.profile_path.exists(),
                      "trace": f"traces/{trace.run_id}.json", **trace.totals()}
        print(f"onboarding: {onboarding}")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda c: run_case(c, expected[c["id"]]), cases))

    passed = sum(r["pass"] for r in results)
    for r in results:
        mark = "PASS" if r["pass"] else "FAIL"
        cost = f"${r['est_cost_usd']:.4f}" if r.get("est_cost_usd") is not None else "-"
        print(f"{mark}  {r['id']:<22} {r['detail']:<55} steps={r.get('model_calls', '-')} {cost}")
    ran = [r for r in results if r.get("est_cost_usd") is not None]
    summary = {
        "model": MODEL,
        "passed": passed,
        "total": len(results),
        "pass_rate": round(passed / len(results), 3) if results else 0.0,
        "avg_cost_usd": round(sum(r["est_cost_usd"] for r in ran) / len(ran), 5) if ran else None,
        "avg_latency_ms": round(sum(r["latency_ms"] for r in ran) / len(ran)) if ran else None,
        "onboarding_cost_usd": onboarding and onboarding["est_cost_usd"],
        "onboarding_latency_ms": onboarding and onboarding["latency_ms"],
        "wall_seconds": round(time.time() - started, 1),
    }
    print(json.dumps(summary, indent=2))
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    path = out / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps({"summary": summary, "onboarding": onboarding, "results": results}, indent=2))
    print(f"saved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
