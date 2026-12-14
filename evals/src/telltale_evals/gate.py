"""CI regression gate (M14-T06): fail when a dev metric drops below its target by more than the
configured tolerance.

    uv run python -m telltale_evals.gate [scorecard.json]   (default: the latest dev scorecard)
    uv run python evals/run.py --fast --gate                 (run, then gate the fresh card)

Rules, per scored row (``evals/targets.yaml``):

- the **floor** is the target moved by its ``tolerance`` (``>=``/``>`` targets: target −
  tolerance; ``<``/``<=``: target + tolerance; no tolerance = the target itself);
- a target that is a **known gap** (measured below target today, listed in ``EVALS.md``) has a
  ``ci_floor`` (= measured value − tolerance when it was recorded): the floor is the looser of
  the two, so CI catches regressions without staying red for gaps we already report. A
  ``ci_floor`` can only ratchet up; raising it as the metric improves is a reviewed change;
- ``op: report`` rows and rows without a target are not gated;
- a row whose target says ``needs_model: true`` is not gated when its suite ran without the
  trained decision model (``model_version`` empty: CI runners have no model files);
- every weakened-system check must still drop; a suite that errors fails the gate.

Exit 0 = gate passes, 1 = a regression (each one printed), 2 = no scorecard.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from telltale_evals.runner import _OPS, load_targets
from telltale_evals.suite import RESULTS_DIR

LOWER_IS_WORSE = (">=", ">")


@dataclass
class GateRow:
    suite: str
    metric: str
    value: float | None
    target: str
    floor: float | None
    status: str  # pass | regressed | not_gated
    why: str = ""


@dataclass
class GateReport:
    rows: list[GateRow] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.failures

    def text(self) -> str:
        gated = [r for r in self.rows if r.status != "not_gated"]
        lines = [
            f"eval gate: {len(gated)} gated metrics, "
            f"{sum(1 for r in gated if r.status == 'pass')} within tolerance, "
            f"{len(self.failures)} failure(s)"
        ]
        lines += [f"  FAIL {f}" for f in self.failures]
        return "\n".join(lines)


def floor_for(t: dict[str, Any]) -> float | None:
    """The CI floor for a target: target ∓ tolerance, loosened to ``ci_floor`` for known gaps."""
    op = t.get("op")
    if op not in _OPS or op == "==":
        return float(t["value"]) if op == "==" else None
    want, tol = float(t["value"]), float(t.get("tolerance") or 0.0)
    floor = want - tol if op in LOWER_IS_WORSE else want + tol
    if t.get("ci_floor") is not None:
        cf = float(t["ci_floor"])
        floor = min(floor, cf) if op in LOWER_IS_WORSE else max(floor, cf)
    return floor


def _holds(op: str, value: float, floor: float) -> bool:
    if op in LOWER_IS_WORSE:  # strictness of the target is kept at the floor ("> 0" stays >)
        return value > floor if (op == ">" and floor == 0.0) else value >= floor
    if op == "==":
        return value == floor
    return value < floor if op == "<" else value <= floor


def gate_card(card: dict[str, Any], targets: dict[str, dict[str, Any]] | None = None) -> GateReport:
    targets = load_targets() if targets is None else targets
    rep = GateReport()
    for s in card.get("suites", []):
        name = s["suite"]
        if s.get("status") == "error":
            rep.failures.append(f"{name}: suite error: {str(s.get('error', ''))[:160]}")
            continue
        no_model = "model_version" in (s.get("artifacts") or {}) and not (
            s["artifacts"].get("model_version")
        )
        for r in s.get("metrics", []):
            if r.get("weakened"):
                if not r.get("passed"):
                    rep.failures.append(f"{name}: weakened check did not drop: {r['name']}")
                continue
            key = r.get("target")
            t = targets.get(key or "")
            if not t or t.get("op") == "report":
                continue
            value = r.get("value")
            floor = floor_for(t)
            row = GateRow(name, r["name"], value, key or "", floor, "pass")
            if t.get("needs_model") and no_model:
                row.status, row.why = "not_gated", "no trained decision model in this run"
            elif not isinstance(value, int | float) or floor is None:
                row.status, row.why = "regressed", "no value"
            elif not _holds(t["op"], float(value), floor):
                row.status = "regressed"
                gap = " (known gap: ci_floor)" if t.get("ci_floor") is not None else ""
                row.why = f"{value:.4g} vs floor {t['op']}{floor:.4g}{gap}"
            if row.status == "regressed":
                rep.failures.append(f"{name}: {r['name']}: {row.why} [target {key}]")
            rep.rows.append(row)
    return rep


def latest_scorecard(results: Path | None = None) -> Path | None:
    cards = sorted((results or RESULTS_DIR).glob("*/scorecard.json"))
    return cards[-1] if cards else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="telltale_evals.gate", description=__doc__.split("\n")[0])
    ap.add_argument("scorecard", nargs="?", type=Path, help="scorecard.json (default: latest)")
    ap.add_argument("--targets", type=Path, default=None, help="targets.yaml (default: evals/)")
    args = ap.parse_args(argv)
    path = args.scorecard or latest_scorecard()
    if path is None or not path.is_file():
        print("no scorecard: run `uv run python evals/run.py --fast` first", file=sys.stderr)
        return 2
    card = json.loads(path.read_text(encoding="utf-8"))
    rep = gate_card(card, load_targets(args.targets) if args.targets else None)
    print(f"{path}\n{rep.text()}")
    return 0 if rep.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
