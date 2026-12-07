"""H01-T01 error analysis: export every dev error, join hand-written cause tags, write a report.

Errors come from the same runs the M14 suites score:

* **sensor** errors: every false positive / false negative of each sensor on its dev set
  (``evals/data/sensors/<sensor>/dev.yaml``); model sensors are run twice, decision service up
  (``mode: model``) and down (``mode: fallback``), exactly like ``sensor.dev``;
* **decision** errors: realistic decide items (what the sensors send to the decision service)
  whose model label at the serving threshold disagrees with the case's intent label.

Cause tags live in ``evals/data/h01/error_tags.yaml`` (one entry per ``sensor:case``; written
by reading each case, never by running a fix first). ``python -m telltale_evals.errors`` re-runs
the export, checks every error has a tag (100% coverage) and writes
``evals/results/<date>/error_analysis.md`` plus ``errors_dev.jsonl``.

Only dev data is read: held-out sets are never opened here (the H01 leakage rule).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from telltale_evals.suite import DATA_DIR, RESULTS_DIR

TAGS_PATH = DATA_DIR / "h01" / "error_tags.yaml"
CAUSES = (
    "rule_too_broad",
    "rule_too_narrow",
    "model_misread",
    "missing_context",
    "label_wrong",
    "harness_artefact",
)


@dataclass(frozen=True)
class ErrorRecord:
    kind: str  # sensor | decision
    sensor: str
    mode: str  # model | fallback | rules (deterministic sensors) | decision
    case: str
    error: str  # fp | fn
    expect: bool
    predicted_severity: str | None
    labels: tuple[str, ...]
    source: str
    tags: tuple[str, ...]
    note: str
    probability: float | None = None

    @property
    def key(self) -> str:
        return f"{self.sensor}:{self.case}"


def _sensor_errors(split: str) -> tuple[list[ErrorRecord], dict[str, dict[str, int]]]:
    from telltale_evals.metrics import Confusion  # noqa: PLC0415
    from telltale_evals.sensorsets import (  # noqa: PLC0415
        MODEL_SENSORS,
        SENSORS,
        load_cases,
        registry_for,
        run_case,
    )
    from telltale_evals.services import DOWN_URL, decide_url, decision_service  # noqa: PLC0415

    def run(sensor: str) -> list[Any]:
        reg = registry_for(sensor)
        return [run_case(sensor, c, registry=reg) for c in load_cases(sensor, split)]

    results: dict[tuple[str, str], list[Any]] = {}
    for sensor in SENSORS:
        if sensor not in MODEL_SENSORS:
            results[(sensor, "rules")] = run(sensor)
    with decision_service() as svc, decide_url(svc.url):
        for sensor in MODEL_SENSORS:
            results[(sensor, "model")] = run(sensor)
    with decide_url(DOWN_URL):
        for sensor in MODEL_SENSORS:
            results[(sensor, "fallback")] = run(sensor)

    out: list[ErrorRecord] = []
    counts: dict[str, dict[str, int]] = {}
    for (sensor, mode), res in results.items():
        c = Confusion.from_pairs([(r.case.expect, r.predicted) for r in res])
        counts[f"{sensor}/{mode}"] = {"fp": c.fp, "fn": c.fn, "tp": c.tp, "tn": c.tn}
        for r in res:
            if r.case.expect == r.predicted:
                continue
            out.append(
                ErrorRecord(
                    kind="sensor",
                    sensor=sensor,
                    mode=mode,
                    case=r.case.id,
                    error="fn" if r.case.expect else "fp",
                    expect=r.case.expect,
                    predicted_severity=r.severity,
                    labels=tuple(r.labels),
                    source=r.case.source,
                    tags=tuple(r.case.tags),
                    note=r.case.note,
                )
            )
    return out, counts


def _decision_errors(split: str) -> tuple[list[ErrorRecord], dict[str, dict[str, int]]]:
    from telltale_evals.metrics import Confusion  # noqa: PLC0415
    from telltale_evals.services import decision_service  # noqa: PLC0415
    from telltale_evals.suites.decision import (  # noqa: PLC0415
        SENSOR_QUESTION,
        realistic_items,
        thresholds,
    )
    from telltale_models.questions import QUESTIONS as QS  # noqa: PLC0415

    question_sensor = {q: s for s, q in SENSOR_QUESTION.items()}
    thr = thresholds()
    out: list[ErrorRecord] = []
    counts: dict[str, dict[str, int]] = {}
    with decision_service() as svc:
        items = realistic_items(split, svc.url)
        clf = svc.engine.model
        for q, its in items.items():
            pairs = []
            for it in its:
                if clf is None:
                    continue
                ((p, _n),) = clf.predict(q, [(it["context"], it["extra"])])
                prob = float(p[QS[q].positive])
                pred = prob >= thr[q]
                pairs.append((bool(it["label"]), pred))
                if pred == bool(it["label"]):
                    continue
                out.append(
                    ErrorRecord(
                        kind="decision",
                        sensor=question_sensor[q],
                        mode="decision",
                        case=it["case"],
                        error="fn" if it["label"] else "fp",
                        expect=bool(it["label"]),
                        predicted_severity=None,
                        labels=(),
                        source=it["source"],
                        tags=(),
                        note="",
                        probability=round(prob, 4),
                    )
                )
            c = Confusion.from_pairs(pairs)
            counts[f"decision/{q}"] = {"fp": c.fp, "fn": c.fn, "tp": c.tp, "tn": c.tn}
    return out, counts


def export_errors(split: str = "dev") -> tuple[list[ErrorRecord], dict[str, dict[str, int]]]:
    """Every sensor and decision error on ``split`` (dev only: held-out is refused)."""
    if split != "dev":
        raise ValueError("error analysis reads dev data only (held-out stays unseen, H01)")
    sensor, c1 = _sensor_errors(split)
    decision, c2 = _decision_errors(split)
    return sensor + decision, {**c1, **c2}


# --- tags ---------------------------------------------------------------------------------


def load_tags(path: Path = TAGS_PATH) -> dict[str, dict[str, Any]]:
    """``sensor:case`` → {cause, fix, note}; validates causes."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    groups = data.get("groups") or {}
    out: dict[str, dict[str, Any]] = {}
    for key, raw in (data.get("errors") or {}).items():
        cause = raw.get("cause")
        if cause not in CAUSES:
            raise ValueError(f"{key}: unknown cause {cause!r} (one of {CAUSES})")
        fix = raw.get("fix")
        if fix not in groups:
            raise ValueError(f"{key}: fix group {fix!r} not defined under groups")
        out[key] = {**raw, "group": groups[fix]}
    return out


def coverage(errors: list[ErrorRecord], tags: dict[str, dict[str, Any]]) -> list[str]:
    """Error keys without a tag (must be empty: the analysis covers 100% of dev errors)."""
    return sorted({e.key for e in errors} - set(tags))


# --- report -------------------------------------------------------------------------------


def report(
    errors: list[ErrorRecord],
    counts: dict[str, dict[str, int]],
    tags: dict[str, dict[str, Any]],
    *,
    model_version: str | None,
    when: str,
) -> str:
    data = yaml.safe_load(TAGS_PATH.read_text(encoding="utf-8")) or {}
    groups: dict[str, Any] = data.get("groups") or {}
    lines = [
        f"# H01 error analysis — dev errors ({when})",
        "",
        f"Model: {model_version or 'none'} at the serving threshold (config). Source: "
        "`python -m telltale_evals.errors` (re-runs the M14 dev sensor sets with the decision "
        "service up and down, plus the realistic decide items). Cause tags: "
        "`evals/data/h01/error_tags.yaml`, written by reading each case.",
        "",
        "Causes: rule too broad · rule too narrow (a positive no rule covers) · model misread · "
        "missing context (the sensor did not see what decides the case) · label wrong · "
        "harness artefact.",
        "",
        "## Error counts per run (match the M14 2026-12-06 scorecard)",
        "",
        "| run | FP | FN | TP | TN |",
        "|---|---|---|---|---|",
    ]
    for run, c in sorted(counts.items()):
        lines.append(f"| {run} | {c['fp']} | {c['fn']} | {c['tp']} | {c['tn']} |")

    lines += ["", "## Errors per sensor and cause", ""]
    by_sensor: dict[str, Counter[str]] = defaultdict(Counter)
    unique: dict[str, set[str]] = defaultdict(set)
    for e in errors:
        t = tags.get(e.key)
        if t is None:
            continue
        unique[e.sensor].add(e.key)
    for sensor, keys in unique.items():
        for k in keys:
            by_sensor[sensor][tags[k]["cause"]] += 1
    lines += ["| sensor | cases with an error | " + " | ".join(CAUSES) + " |"]
    lines += ["|---|---|" + "---|" * len(CAUSES)]
    for sensor in sorted(by_sensor):
        row = [str(by_sensor[sensor].get(c, 0)) for c in CAUSES]
        lines.append(f"| {sensor} | {len(unique[sensor])} | " + " | ".join(row) + " |")
    total = Counter(tags[k]["cause"] for ks in unique.values() for k in ks)
    lines.append(
        f"| **all** | {sum(len(v) for v in unique.values())} | "
        + " | ".join(str(total.get(c, 0)) for c in CAUSES)
        + " |"
    )

    lines += ["", "## Fix groups (planned fix per group)", ""]
    members: dict[str, list[str]] = defaultdict(list)
    for sensor_keys in unique.values():
        for k in sorted(sensor_keys):
            members[tags[k]["fix"]].append(k)
    for gid, g in groups.items():
        ks = members.get(gid, [])
        if not ks:
            continue
        lines += [
            f"### {gid} — {g['title']} ({len(ks)} case{'s' if len(ks) != 1 else ''})",
            f"- Task: {g['task']}",
            f"- Fix: {g['fix']}",
            "- Cases: " + ", ".join(f"`{k}`" for k in ks),
            "",
        ]

    lines += ["## Every error", ""]
    lines += ["| sensor:case | runs | error | cause | fix | note |", "|---|---|---|---|---|---|"]
    runs: dict[str, list[str]] = defaultdict(list)
    first: dict[str, ErrorRecord] = {}
    for e in errors:
        label = e.mode if e.probability is None else f"decision p={e.probability:.2f}"
        runs[e.key].append(label)
        first.setdefault(e.key, e)
    for k in sorted(runs):
        e, t = first[k], tags.get(k, {})
        note = str(t.get("note", "")).replace("|", "/").replace("\n", " ")
        lines.append(
            f"| `{k}` | {', '.join(runs[k])} | {e.error.upper()} | {t.get('cause', '?')} | "
            f"{t.get('fix', '?')} | {note} |"
        )
    relabels = data.get("relabels") or []
    lines += ["", "## Label fixes in dev (reason recorded; held-out untouched)", ""]
    if not relabels:
        lines.append("None.")
    for r in relabels:
        lines.append(f"- `{r['case']}`: {r['change']} — {r['reason']}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=None, help="results dir (default today's)")
    args = ap.parse_args(argv)
    from telltale_evals.services import model_version  # noqa: PLC0415

    when = date.today().isoformat()
    out_dir = args.out or (RESULTS_DIR / when)
    out_dir.mkdir(parents=True, exist_ok=True)
    errors, counts = export_errors("dev")
    tags = load_tags()
    missing = coverage(errors, tags)
    with (out_dir / "errors_dev.jsonl").open("w", encoding="utf-8") as fh:
        for e in errors:
            fh.write(json.dumps(asdict(e), sort_keys=True) + "\n")
    (out_dir / "error_analysis.md").write_text(
        report(errors, counts, tags, model_version=model_version(), when=when), encoding="utf-8"
    )
    print(f"{len(errors)} error rows, {len({e.key for e in errors})} cases; untagged: {missing}")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
