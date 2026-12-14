"""``make demo-H01``: H01 before/after, the cascade, and the candidate's gate verdict.

Reads the committed results (no model calls, no held-out data):
``evals/results/<latest>/h01_scorecard.json`` (``telltale_evals.h01_report``) and
``models/metrics/h01/selection.json`` (``telltale_models.train.select``). The cascade line is
computed live from the sensors' ``cascade`` function with the shipped defaults.
"""

from __future__ import annotations

import json
import sys

from telltale_evals.suite import REPO_ROOT

SELECTION = REPO_ROOT / "models" / "metrics" / "h01" / "selection.json"


def _cascade_line() -> str:
    from telltale_sensors.model_sensors.common import CascadeSettings, cascade
    from telltale_sensors.model_sensors.rule_hits import RuleHit

    cfg = CascadeSettings()
    rule, certain = RuleHit("x.rule"), RuleHit("x.certain", certain=True)
    cases = (
        ("rule-certain", [certain], 0.1),
        ("agree", [rule], 0.9),
        ("disagree", [rule], 0.1),
        ("model-only", [], 0.99),
    )
    parts = []
    for name, hits, p in cases:
        v = cascade(hits, p, threshold=0.5, fallback=False, top="high", cfg=cfg)
        parts.append(f"{name} → {v.severity}")
    return "cascade: " + " · ".join(parts) + "  (injection: medium until an outlet acts, D-20)"


def main() -> int:
    cards = sorted(REPO_ROOT.glob("evals/results/*/h01_scorecard.json"))
    if not cards or not SELECTION.is_file():
        print("H01 results missing: run the T05 selection and T06 scorecard first")
        return 2
    card = json.loads(cards[-1].read_text())
    s = card["summary"]

    def f(x: float | None) -> str:
        return "–" if x is None else f"{x:.2f}"

    print(
        f"before  high-severity precision {f(s['high_precision']['before'])} | "
        f"overall {f(s['precision']['before'])} (pre-H01 code + tt-mbert-0.2, M14 dev)"
    )
    print(
        f"after   high-severity precision {f(s['high_precision']['after'])} | "
        f"overall {f(s['precision']['after'])} | recall(high) {f(s['high_recall']['after'])}"
        f"   (per-sensor CIs: {cards[-1].with_suffix('.md').relative_to(REPO_ROOT)})"
    )
    held = cards[-1].parent / "h01" / "heldout_before_after.json"
    if held.is_file():
        h = json.loads(held.read_text())["summary"]
        print(
            f"held-out (one logged run): high-severity precision {f(h['high_precision']['after'])}"
            f" | overall {f(h['precision']['before'])} → {f(h['precision']['after'])}"
            f" | recall {f(h['recall']['before'])} → {f(h['recall']['after'])}"
        )
    for sensor, gaps in card.get("gaps", {}).items():
        print(f"  gap {sensor}: {'; '.join(gaps)}")
    print(_cascade_line())
    sel = json.loads(SELECTION.read_text())
    chosen = next((r for r in sel["results"] if r["version"] == sel["chosen"]), None)
    if chosen is None:
        print("candidate: none passed the gate within the latency budget")
        return 1
    gate = "PASS" if chosen["gate_passed"] else "FAIL"
    p95 = max(chosen["p95_ms"].values())
    print(f"candidate {chosen['version']}  gate {gate} (dev + probes)  p95 decide {p95:.0f} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
