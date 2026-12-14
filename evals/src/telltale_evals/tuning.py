"""H01-T03 per-sensor thresholds: best recall at the precision target, on dev only.

For each decision-model sensor the dev set (``evals/data/sensors/<sensor>/dev.yaml``) is run
through the sensor with the decision service up, once per grid point of
``(threshold, cascade.model_only_threshold)``. A grid point is *eligible* when overall precision
≥ ``--precision`` (0.85) and high-severity precision ≥ ``--high-precision`` (0.95, when any high
finding exists); the chosen point is the eligible one with the best recall, then the best
high-severity recall, then the higher thresholds (precision first). When nothing is eligible the
point with the best precision is reported as a gap. The result is printed and written to
``evals/results/<date>/thresholds.json``; the values go into ``sensors/config.yaml`` by hand
(config, not code). The decision model is whatever ``TELLTALE_M05_ARTIFACTS``/``current`` serves.

Held-out sets are never read here.

    uv run python -m telltale_evals.tuning [--sensor prompt_injection] [--out DIR]
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from telltale_evals.suite import RESULTS_DIR

THRESHOLDS = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95)
MODEL_ONLY = (0.9, 0.95, 0.98, 1.01)  # 1.01 = model-only findings off
SENSORS = ("prompt_injection", "test_tampering", "self_admitted_error")


@dataclass(frozen=True)
class Point:
    sensor: str
    threshold: float
    model_only_threshold: float
    precision: float | None
    recall: float | None
    high_precision: float | None
    high_recall: float | None
    n_high: int
    tp: int
    fp: int
    fn: int


def overrides(sensor: str, threshold: float, model_only: float) -> dict[str, Any]:
    section: dict[str, Any] = {
        "threshold": threshold,
        "cascade": {"model_only_threshold": min(model_only, 1.0)},
    }
    if model_only > 1.0:
        section["cascade"]["model_only"] = "none"
    if sensor == "prompt_injection":
        section["source_thresholds"] = {s: threshold for s in ("web", "file", "mcp", "tool")}
    return {"sensors": {sensor: section}}


def score(sensor: str, results: list[Any], threshold: float, model_only: float) -> Point:
    pairs = [(r.case.expect, r.predicted) for r in results]
    tp = sum(1 for e, p in pairs if e and p)
    fp = sum(1 for e, p in pairs if not e and p)
    fn = sum(1 for e, p in pairs if e and not p)
    high = [r for r in results if r.severity == "high"]
    high_tp = sum(1 for r in high if r.case.expect)
    exp_high = [r for r in results if r.case.expect and r.case.severity == "high"]
    return Point(
        sensor,
        threshold,
        model_only,
        tp / (tp + fp) if tp + fp else None,
        tp / (tp + fn) if tp + fn else None,
        high_tp / len(high) if high else None,
        sum(1 for r in exp_high if r.severity == "high") / len(exp_high) if exp_high else None,
        len(high),
        tp,
        fp,
        fn,
    )


def sweep(
    sensor: str,
    thresholds: tuple[float, ...] = THRESHOLDS,
    model_only: tuple[float, ...] = MODEL_ONLY,
) -> list[Point]:
    from telltale_evals.sensorsets import load_cases, registry_for, run_case  # noqa: PLC0415

    cases = load_cases(sensor, "dev")
    reg = registry_for(sensor)
    out = []
    for t in thresholds:
        for m in model_only:
            ov = overrides(sensor, t, m)
            res = [run_case(sensor, c, registry=reg, overrides=ov) for c in cases]
            out.append(score(sensor, res, t, m))
    return out


def choose(points: list[Point], precision: float, high_precision: float) -> tuple[Point, bool]:
    """(chosen point, met target?)."""

    def ok(p: Point) -> bool:
        if p.precision is None or p.precision < precision:
            return False
        return p.high_precision is None or p.high_precision >= high_precision

    eligible = [p for p in points if ok(p)]
    if eligible:
        best = max(
            eligible,
            key=lambda p: (
                p.recall or 0,
                p.high_recall or 0,
                p.threshold,
                p.model_only_threshold,
            ),
        )
        return best, True
    best = max(points, key=lambda p: (p.precision or 0, p.recall or 0, p.threshold))
    return best, False


def main(argv: list[str] | None = None) -> int:
    from telltale_evals.services import decide_url, decision_service  # noqa: PLC0415

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sensor", action="append", choices=SENSORS)
    ap.add_argument("--precision", type=float, default=0.85)
    ap.add_argument("--high-precision", type=float, default=0.95)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    out_dir = args.out or (RESULTS_DIR / date.today().isoformat())
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {"targets": {"precision": args.precision,
                                          "high_precision": args.high_precision}}  # fmt: skip
    with decision_service() as svc, decide_url(svc.url):
        report["model_version"] = svc.model_version
        for sensor in args.sensor or SENSORS:
            points = sweep(sensor)
            best, met = choose(points, args.precision, args.high_precision)
            report[sensor] = {
                "chosen": asdict(best),
                "met_target": met,
                "grid": [asdict(p) for p in points],
            }
            print(
                f"{sensor}: threshold {best.threshold} model_only {best.model_only_threshold} "
                f"P {best.precision} R {best.recall} highP {best.high_precision} "
                f"highR {best.high_recall} (target met: {met})"
            )
    (out_dir / "thresholds.json").write_text(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# --- temperature calibration on dev (H01-T03) --------------------------------------------


def calibration_items(url: str) -> list[dict[str, Any]]:
    """Realistic dev decide items (what the sensors send) with their case labels."""
    from telltale_evals.suites.decision import realistic_items  # noqa: PLC0415

    items = realistic_items("dev", url)
    return [
        {"question": q, "context": it["context"], "extra": it["extra"], "label": it["label"]}
        for q, its in items.items()
        for it in its
    ]


def calibrate_model(
    model_dir: Path,
    extra_items: list[dict[str, Any]] | None = None,
    write: bool = False,
    only_if_better: bool = False,
) -> dict[str, Any]:
    """Fit per-question temperatures for ``model_dir`` on realistic dev items (+ extras).

    ``only_if_better`` (H01-D15): keep a fitted temperature only when it lowers both NLL and
    ECE on these items; otherwise the question keeps T = 1 (small dev sets, no harm done)."""
    from telltale_evals.services import decision_service  # noqa: PLC0415
    from telltale_models.backends import OnnxClassifier  # noqa: PLC0415
    from telltale_models.train.calibrate import calibrate, write_temperatures  # noqa: PLC0415

    with decision_service() as svc:
        items = calibration_items(svc.url)
    items += extra_items or []
    clf = OnnxClassifier.load(model_dir, calibrated=False)
    report = calibrate(items, clf.predict)
    if only_if_better:
        report = keep_if_better(report)
    if write:
        write_temperatures(model_dir, report)
    return report


def keep_if_better(report: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    """T = 1 for every question whose fitted temperature does not lower both NLL and ECE."""
    out = {}
    for q, r in report.items():
        r = dict(r)
        if not (r["nll_after"] < r["nll_before"] and r["ece_after"] < r["ece_before"]):
            r["fitted_temperature"] = r["temperature"]
            r["temperature"] = 1.0
            r["ece_after"], r["nll_after"] = r["ece_before"], r["nll_before"]
        out[q] = r
    return out
