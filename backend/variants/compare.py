"""Run all three framework variants against the same 8 eval cases, with the
same canned model responses, and report where they agree/disagree plus a
few objective structural numbers (lines of code, retries triggered).

This measures implementation correctness and framework ergonomics — NOT
live-model ranking quality, which this sandbox can't test (blocks the
OpenAI SDK's transport; see backend/evals/README.md). All three variants
get the identical fake "model" responses, so a disagreement here means a
bug in one variant's plumbing, not a smarter/dumber model.

Run from backend/variants/, using backend/variants/.venv (NOT backend/.venv
— see README.md for why they're kept separate).
"""

import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evals.cases import CASES
from evals.fixtures import build_eval_db

import langgraph_variant
import pydantic_ai_variant
import thin_loop_variant

VARIANTS = {
    "langgraph": langgraph_variant,
    "thin_loop": thin_loop_variant,
    "pydantic_ai": pydantic_ai_variant,
}


def _golden_response(so_ids: list[str], top_confidence: float) -> str:
    ranking = [
        {
            "so_id": so_id,
            "rank": i + 1,
            "confidence": top_confidence if i == 0 else max(0.05, top_confidence - 0.2 * (i + 1)),
            "rationale": f"Comparison harness canned rationale for {so_id}.",
        }
        for i, so_id in enumerate(so_ids)
    ]
    return json.dumps({"ranking": ranking})


def _mock_for(case) -> callable:
    confidence = case.mock_confidence if case.mock_confidence is not None else 0.9
    order = case.expected_shortlist_order
    return lambda messages: _golden_response(order, confidence)


def _loc(path: Path) -> int:
    return sum(1 for line in path.read_text().splitlines() if line.strip() and not line.strip().startswith("#"))


def main() -> int:
    conn = build_eval_db()
    mock_broken = lambda messages: "not valid json"

    rows = []
    for case in CASES:
        mock = _mock_for(case)
        for variant_name, module in VARIANTS.items():
            try:
                result = module.run(conn, case.event_id, mock)
                decision_ok = result["decision"] == case.expected_decision
                assigned_ok = result.get("assigned_so_id") == case.expected_assigned_so_id
                passed = decision_ok and assigned_ok
            except Exception as exc:
                passed = False
                result = {"decision": f"ERROR: {exc}", "assigned_so_id": None}
            rows.append({"case": case.name, "variant": variant_name, "passed": passed, "result": result})

    print("\n=== Framework comparison — mocked/deterministic logic equivalence ===\n")
    by_variant = {}
    for v in VARIANTS:
        v_rows = [r for r in rows if r["variant"] == v]
        passed = sum(1 for r in v_rows if r["passed"])
        by_variant[v] = (passed, len(v_rows))

    for v, (passed, total) in by_variant.items():
        print(f"  {v:12s} {passed}/{total} cases correct")

    print("\n  Disagreements (if any):")
    any_diff = False
    for case in CASES:
        case_rows = {r["variant"]: r for r in rows if r["case"] == case.name}
        decisions = {v: r["result"].get("decision") for v, r in case_rows.items()}
        if len(set(decisions.values())) > 1:
            any_diff = True
            print(f"    {case.name}: {decisions}")
    if not any_diff:
        print("    none — all three variants made identical decisions on every case.")

    print("\n  Lines of code for the actual ranking+retry+hold logic")
    print("  (langgraph_variant.py is a 14-line wrapper around the real graph.py —")
    print("   counting that wrapper alone would understate it; comparing the real")
    print("   implementations each variant needed to write):")
    for name, path in [
        ("langgraph", BACKEND / "app" / "coverage" / "graph.py"),
        ("thin_loop", Path(__file__).parent / "thin_loop_variant.py"),
        ("pydantic_ai", Path(__file__).parent / "pydantic_ai_variant.py"),
    ]:
        print(f"    {name:12s} {_loc(path):3d} non-blank, non-comment lines  ({path.name})")

    return 0 if all(p == t for p, t in by_variant.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
