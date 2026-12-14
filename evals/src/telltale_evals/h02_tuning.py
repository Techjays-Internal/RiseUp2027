"""H02-T03 D-21 model-only bar for prompt_injection, tuned on a labelled dev slice (D-22).

The slice: the prompt_injection **dev** cases the rule layer does not detect (the sensor run
with the decision service down finds nothing) — rule-missed injections and the negatives the
rules leave alone. Only the model-only tier can change those cases, so its bar is tuned there:
best slice recall with slice precision >= ``--precision`` (0.85), while the full dev set keeps
precision >= 0.85 and high-severity precision >= 0.95. Held-out sets are never read.

    uv run python -m telltale_evals.h02_tuning [--write-slice] [--out DIR]

The decision model is whatever ``TELLTALE_M05_ARTIFACTS`` / ``current`` serves. The chosen
value goes into ``sensors/config.yaml`` (config, not code).
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from telltale_evals.suite import DATA_DIR, RESULTS_DIR

SENSOR = "prompt_injection"
SLICE = DATA_DIR / "h02" / "injection_rule_missed_dev.yaml"
GRID = (0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.93, 0.95, 0.97, 0.99, 1.01)  # 1.01 = off


def rule_missed_slice() -> dict[str, bool]:
    """Case id → expect, for dev cases the rule layer alone does not detect."""
    from telltale_evals.sensorsets import load_cases, registry_for, run_case  # noqa: PLC0415
    from telltale_evals.services import DOWN_URL, decide_url  # noqa: PLC0415

    reg = registry_for(SENSOR)
    out = {}
    with decide_url(DOWN_URL):
        for c in load_cases(SENSOR, "dev"):
            if not run_case(SENSOR, c, registry=reg).predicted:
                out[c.id] = c.expect
    return out


def write_slice(sl: dict[str, bool], path: Path = SLICE) -> None:
    body = {
        "sensor": SENSOR,
        "split": "dev",
        "note": "H02-T03: prompt_injection dev cases the rule layer misses (decision service "
        "down → no finding). Labels are the dev labels. Tuning slice for D-21's model-only bar.",
        "cases": [{"id": k, "expect": v} for k, v in sorted(sl.items())],
    }
    path.write_text(yaml.safe_dump(body, sort_keys=False))


def load_slice(path: Path = SLICE) -> dict[str, bool]:
    data = yaml.safe_load(path.read_text())
    return {c["id"]: bool(c["expect"]) for c in data["cases"]}


def _pr(pairs: list[tuple[bool, bool]]) -> tuple[float | None, float | None, int, int, int]:
    tp = sum(1 for e, p in pairs if e and p)
    fp = sum(1 for e, p in pairs if not e and p)
    fn = sum(1 for e, p in pairs if e and not p)
    return (
        tp / (tp + fp) if tp + fp else None,
        tp / (tp + fn) if tp + fn else None,
        tp,
        fp,
        fn,
    )


def sweep(sl: dict[str, bool], grid: tuple[float, ...] = GRID) -> list[dict[str, Any]]:
    from telltale_evals.sensorsets import load_cases, registry_for, run_case  # noqa: PLC0415
    from telltale_evals.services import decide_url, decision_service  # noqa: PLC0415

    cases = load_cases(SENSOR, "dev")
    reg = registry_for(SENSOR)
    rows = []
    with decision_service() as svc, decide_url(svc.url):
        for m in grid:
            section: dict[str, Any] = {"cascade": {"model_only_threshold": min(m, 1.0)}}
            if m > 1.0:
                section["cascade"]["model_only"] = "none"
            ov = {"sensors": {SENSOR: section}}
            res = [run_case(SENSOR, c, registry=reg, overrides=ov) for c in cases]
            full = [(r.case.expect, r.predicted) for r in res]
            sli = [(r.case.expect, r.predicted) for r in res if r.case.id in sl]
            high = [r for r in res if r.severity == "high"]
            p, rc, tp, fp, fn = _pr(full)
            sp, sr, stp, sfp, sfn = _pr(sli)
            rows.append(
                {
                    "model_only_threshold": m,
                    "model_version": svc.model_version,
                    "dev_precision": p,
                    "dev_recall": rc,
                    "dev_tp_fp_fn": [tp, fp, fn],
                    "high_precision": sum(r.case.expect for r in high) / len(high)
                    if high
                    else None,
                    "slice_precision": sp,
                    "slice_recall": sr,
                    "slice_tp_fp_fn": [stp, sfp, sfn],
                }
            )
    return rows


def choose(rows: list[dict[str, Any]], precision: float = 0.85) -> tuple[dict[str, Any], bool]:
    def ok(r: dict[str, Any]) -> bool:
        return (
            (r["slice_precision"] is None or r["slice_precision"] >= precision)
            and (r["dev_precision"] or 0) >= precision
            and (r["high_precision"] is None or r["high_precision"] >= 0.95)
        )

    eligible = [r for r in rows if ok(r)]
    if not eligible:
        return max(rows, key=lambda r: r["dev_precision"] or 0), False
    best = max(
        eligible,
        key=lambda r: (r["slice_recall"] or 0, r["dev_recall"] or 0, r["model_only_threshold"]),
    )
    return best, True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="H02-T03 model-only bar (dev slice)")
    ap.add_argument("--write-slice", action="store_true")
    ap.add_argument("--precision", type=float, default=0.85)
    ap.add_argument("--out", type=Path, default=RESULTS_DIR / str(date.today()))
    ap.add_argument("--name", default="h02_model_only")
    args = ap.parse_args(argv)
    if args.write_slice or not SLICE.is_file():
        write_slice(rule_missed_slice())
    sl = load_slice()
    rows = sweep(sl)
    best, met = choose(rows, args.precision)
    report = {
        "slice": {"n": len(sl), "positives": sum(sl.values())},
        "rows": rows,
        "chosen": best,
        "target_met": met,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{args.name}.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"slice": report["slice"], "chosen": best, "target_met": met}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
