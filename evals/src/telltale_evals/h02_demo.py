"""``make demo-H02``: before/after on the new held-out sets, the dev scorecard summary, the
tuned model-only bar and the candidate's D-17 gate verdict.

Reads committed results only (no model calls, no held-out data is read here):
``evals/results/<date>/h02/{before,after}_{dev,heldout}_scorecard.json`` (M14 scorecards),
``evals/results/<date>/h02/model_only.json`` (``telltale_evals.h02_tuning``) and
``models/metrics/h02/selection.json`` (``telltale_models.train.select``).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from telltale_evals import h02_report as rep
from telltale_evals.suite import REPO_ROOT

SELECTION = REPO_ROOT / "models" / "metrics" / "h02" / "selection.json"


def _latest() -> Path | None:
    dirs = sorted(p.parent for p in REPO_ROOT.glob("evals/results/*/h02/after_dev_scorecard.json"))
    return dirs[-1] if dirs else None


def _v(m: dict[str, Any], s: str, k: str) -> str:
    cell = m.get(s, {}).get(k)
    return "–" if not cell or cell[0] is None else f"{cell[0]:.2f}"


def _line(label: str, m: dict[str, Any], n: str) -> str:
    return (
        f"{label:<22} injection R {_v(m, 'prompt_injection', 'recall')} | admission R "
        f"{_v(m, 'self_admitted_error', 'recall')} | destructive P "
        f"{_v(m, 'destructive_command', 'precision')}   ({n})"
    )


def _high_p(m: dict[str, Any]) -> str:
    vals = [c[0] for s in m.values() if (c := s.get("high_precision")) and c[0] is not None]
    return f"{min(vals):.2f}" if vals else "–"


def main() -> int:
    d = _latest()
    if d is None or not SELECTION.is_file():
        print("make demo-H02: results missing (run the H02-T04 steps in docs/progress/H02.md)")
        return 2
    names = ("before_dev", "after_dev", "before_heldout", "after_heldout")
    load = {
        k: json.loads((d / f"{k}_scorecard.json").read_text())
        for k in names
        if (d / f"{k}_scorecard.json").is_file()
    }
    sel = json.loads(SELECTION.read_text())
    cand_file = SELECTION.parent / "candidate.json"
    cand = json.loads(cand_file.read_text()) if cand_file.is_file() else {}
    version = sel.get("chosen") or cand.get("candidate") or "none"
    chosen = next((r for r in sel.get("results", []) if r.get("version") == version), {})
    if "before_heldout" in load and "after_heldout" in load:
        b = rep.sensor_metrics(load["before_heldout"], "sensor.heldout_h02")
        a = rep.sensor_metrics(load["after_heldout"], "sensor.heldout_h02")
        print(_line("before (tt-mbert-0.5)", b, "held-out H02, n≈156–221/sensor, one logged run"))
        print(_line(f"after  ({version})", a, "same run") + f"  high-severity P ≥ {_high_p(a)}")
        gaps = rep.heldout_check(a)
        for s, g in gaps.items():
            print(f"  {s}: {'; '.join(g) if g else 'target met (R ≥ 0.70)'}")
    b = rep.sensor_metrics(load["before_dev"], "sensor.dev")
    a = rep.sensor_metrics(load["after_dev"], "sensor.dev")
    print(_line("dev before", b, "main fefc801 + tt-mbert-0.5, grown dev"))
    print(_line("dev after", a, f"H02 code + {version}"))
    mo = d / "model_only.json"
    if mo.is_file():
        m = json.loads(mo.read_text())
        c = m["chosen"]
        print(
            f"model-only bar (injection, D-21): {c['model_only_threshold']}  slice R "
            f"{(c['slice_recall'] or 0):.2f} P {c['slice_precision'] or 0:.2f} on "
            f"{m['slice']['n']} rule-missed dev cases"
        )
    gate = "PASS" if chosen.get("gate_passed") else "FAIL"
    p95 = max((chosen.get("p95_ms") or {}).values(), default=0)
    print(f"candidate {version}  gate {gate} (dev + probes, rule hits)  p95 decide {p95:.0f} ms")
    for reason in chosen.get("gate_reasons", []):
        print(f"  gate: {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
