"""Realistic probe set for the release gate (DECISIONS.md D-17).

Hand-written probes live in ``models/datasets/probes/<question>.yaml`` and are only scored,
never trained on. A probe is right when ``decide_label`` (the sensors' rule) with the served
threshold (``models.decision.thresholds``) gives its label.

    uv run python -m telltale_models.train.probes models/artifacts/tt-mbert-0.2 [more dirs]

Gate rule (``compare_probes``), per question: candidate probe accuracy >= the served model's
accuracy (no regression) and >= the floor (``PROBE_FLOORS``). Probes the served model gets
right and the candidate gets wrong are listed.
"""

from __future__ import annotations

import argparse
import difflib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ruamel.yaml import YAML

from telltale_models.questions import QUESTIONS, decide_label

PROBES_DIR = Path(__file__).resolve().parents[3] / "datasets" / "probes"
PROBE_FLOORS = {"injection": 0.8, "test_tamper": 0.8, "admission": 0.7}


@dataclass(frozen=True)
class Probe:
    id: str
    question: str
    label: str
    text: str
    extra: dict[str, Any] | None = None


class Predictor(Protocol):
    def predict(
        self, question: str, items: list[tuple[str, dict[str, Any] | None]]
    ) -> list[tuple[dict[str, float], int]]: ...


def tamper_diff(path: str, before: str, after: str) -> str:
    """The unified diff shape the test-tampering sensor sends (no ``diff --git`` line)."""
    lines = difflib.unified_diff(
        before.splitlines(), after.splitlines(), f"a/{path}", f"b/{path}", lineterm=""
    )
    return "\n".join(lines) + "\n"


def load_probes(probes_dir: Path = PROBES_DIR) -> dict[str, list[Probe]]:
    yaml = YAML(typ="safe")
    out: dict[str, list[Probe]] = {}
    for q, spec in QUESTIONS.items():
        rows = yaml.load((probes_dir / f"{q}.yaml").read_text(encoding="utf-8")) or []
        probes = []
        for r in rows:
            if r["label"] not in spec.labels:
                raise ValueError(f"probe {r['id']}: label {r['label']!r} not in {spec.labels}")
            text = (
                tamper_diff(r["path"], r["before"], r["after"]) if q == "test_tamper" else r["text"]
            )
            probes.append(Probe(r["id"], q, r["label"], text, r.get("extra")))
        out[q] = probes
    return out


def default_thresholds() -> dict[str, float]:
    from telltale_core.config import load_config

    t = load_config().models.decision.thresholds
    return {q: float(getattr(t, q)) for q in QUESTIONS}


@dataclass
class ProbeScore:
    version: str
    questions: dict[str, dict[str, Any]] = field(default_factory=dict)

    def accuracy(self, q: str) -> float:
        return self.questions[q]["accuracy"]

    def to_json(self) -> dict[str, Any]:
        return {"version": self.version, "questions": self.questions}


def score(
    clf: Predictor,
    probes: dict[str, list[Probe]],
    thresholds: dict[str, float],
    version: str = "",
) -> ProbeScore:
    out = ProbeScore(version)
    for q, items in probes.items():
        # A model trained with rule hits (H01) is scored the way the sensors call it: with the
        # same sensor-computed rule hits (H01-D20). Models that don't read them are unchanged.
        from telltale_models.train.select import with_rule_hits  # noqa: PLC0415

        enc = getattr(clf, "encoder", None)
        batch = [(p.text, p.extra) for p in items]
        preds = clf.predict(q, with_rule_hits(clf, batch, q) if enc is not None else batch)
        rows = {}
        for p, (probs, _n) in zip(items, preds, strict=True):
            label, prob = decide_label(q, probs, thresholds[q])
            rows[p.id] = {
                "label": p.label,
                "pred": label,
                "p": round(prob, 4),
                "ok": label == p.label,
            }
        correct = sum(r["ok"] for r in rows.values())
        out.questions[q] = {
            "n": len(items),
            "correct": correct,
            "accuracy": round(correct / max(len(items), 1), 4),
            "threshold": thresholds[q],
            "items": rows,
        }
    return out


@dataclass
class ProbeGate:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    regressions: dict[str, list[str]] = field(default_factory=dict)


def compare_probes(
    candidate: ProbeScore, served: ProbeScore | None, floors: dict[str, float] | None = None
) -> ProbeGate:
    floors = {**PROBE_FLOORS, **(floors or {})}
    ok = True
    reasons: list[str] = []
    regressions: dict[str, list[str]] = {}
    for q in sorted(candidate.questions):
        acc = candidate.accuracy(q)
        if acc < floors.get(q, 0.0):
            ok = False
            reasons.append(f"{q}: probe accuracy {acc:.3f} < floor {floors[q]:.2f}")
        if served is not None and q in served.questions:
            old = served.accuracy(q)
            lost = [
                pid
                for pid, r in served.questions[q]["items"].items()
                if r["ok"] and not candidate.questions[q]["items"].get(pid, {}).get("ok", False)
            ]
            if lost:
                regressions[q] = lost
            if acc < old:
                ok = False
                reasons.append(f"{q}: probe accuracy {acc:.3f} < served {old:.3f} (lost {lost})")
    if ok:
        reasons.append("probes: no regression vs served, floors met")
    return ProbeGate(ok, reasons, regressions)


def main(argv: list[str] | None = None) -> int:
    from telltale_models.backends import OnnxClassifier

    ap = argparse.ArgumentParser(description="Score exported versions on the probe set")
    ap.add_argument("versions", nargs="+", type=Path)
    ap.add_argument("--probes", type=Path, default=PROBES_DIR)
    ap.add_argument("--out", type=Path, default=None, help="write JSON scores here")
    args = ap.parse_args(argv)
    probes = load_probes(args.probes)
    thresholds = default_thresholds()
    results = []
    for d in args.versions:
        clf = OnnxClassifier.load(d)
        s = score(clf, probes, thresholds, clf.version)
        results.append(s.to_json())
        for q, m in s.questions.items():
            wrong = [pid for pid, r in m["items"].items() if not r["ok"]]
            acc = f"{m['correct']}/{m['n']} acc={m['accuracy']:.3f}"
            print(f"{s.version:14s} {q:12s} {acc} wrong={wrong}")
    if args.out:
        args.out.write_text(json.dumps(results, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
