"""Release gate (M05-T03): promote a trained version only if it beats the current one on dev
precision and is not worse on recall.

    uv run python -m telltale_models.train.gate models/artifacts/tt-mbert-0.2 [--promote]

Rules (per question present in both versions):
* no question may lose dev precision;
* no question may lose dev recall by more than ``--recall-tolerance`` (default 0);
* mean dev precision must not be lower (a tie is allowed, D-24: realistic dev sets saturate;
  the probe gate then decides).
Probe gate (DECISIONS.md D-17, ``telltale_models.train.probes``): when both versions are
exported, the candidate must also have no probe regression vs the served version and meet
each question's probe accuracy floor (``--no-probes`` skips it, e.g. for tiny test models).
With no current version the candidate is promoted. Promotion points
``<artifacts>/current`` at the candidate and copies its metrics to ``models/metrics/``.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MODELS_DIR = Path(__file__).resolve().parents[3]
METRICS_DIR = MODELS_DIR / "metrics"


@dataclass
class GateResult:
    promote: bool
    reasons: list[str] = field(default_factory=list)


def compare(
    candidate: dict[str, Any], current: dict[str, Any] | None, recall_tolerance: float = 0.0
) -> GateResult:
    if current is None:
        return GateResult(True, ["no current version"])
    cq, oq = candidate["questions"], current["questions"]
    shared = sorted(set(cq) & set(oq))
    if not shared:
        return GateResult(False, ["no question in common with the current version"])
    reasons: list[str] = []
    ok = True
    for q in shared:
        if cq[q]["precision"] < oq[q]["precision"]:
            ok = False
            reasons.append(
                f"{q}: dev precision {cq[q]['precision']:.4f} < {oq[q]['precision']:.4f}"
            )
        if cq[q]["recall"] < oq[q]["recall"] - recall_tolerance:
            ok = False
            reasons.append(f"{q}: dev recall {cq[q]['recall']:.4f} < {oq[q]['recall']:.4f}")
    mean_c = sum(cq[q]["precision"] for q in shared) / len(shared)
    mean_o = sum(oq[q]["precision"] for q in shared) / len(shared)
    if mean_c < mean_o:
        ok = False
        reasons.append(f"mean dev precision {mean_c:.4f} below {mean_o:.4f}")
    if ok:
        reasons.append(f"mean dev precision {mean_c:.4f} >= {mean_o:.4f}, recall not worse")
    return GateResult(ok, reasons)


def rescore(run_dir: Path, dev_paths: dict[str, str]) -> dict[str, Any]:
    """Score an exported version (``meta.json`` + ONNX) on the given dev files, choosing each
    question's threshold by best F1 on that set (same procedure for both versions)."""
    from telltale_models.backends import OnnxClassifier
    from telltale_models.datasets.common import read_jsonl
    from telltale_models.train.config import REPO_ROOT
    from telltale_models.train.metrics import question_metrics

    clf = OnnxClassifier.load(run_dir)
    out: dict[str, Any] = {"version": clf.version, "questions": {}}
    for q, p in dev_paths.items():
        if q not in clf.heads:
            continue
        path = Path(p) if Path(p).is_absolute() else REPO_ROOT / p
        exs = read_jsonl(path)
        probs = [pr for pr, _ in clf.predict(q, [(ex.text, ex.extra) for ex in exs])]
        out["questions"][q] = question_metrics(q, [ex.label for ex in exs], probs)
    return out


def probe_gate(candidate: Path, served: Path | None, probes_dir: Path | None = None) -> Any:
    """Score the candidate (and the served version) on the probe set; compare (D-17)."""
    from telltale_models.backends import OnnxClassifier
    from telltale_models.train import probes as pr

    items = pr.load_probes(probes_dir or pr.PROBES_DIR)
    thresholds = pr.default_thresholds()
    cand_clf = OnnxClassifier.load(candidate)
    cand = pr.score(cand_clf, items, thresholds, cand_clf.version)
    old = None
    if served is not None:
        served_clf = OnnxClassifier.load(served)
        old = pr.score(served_clf, items, thresholds, served_clf.version)
    for s in (cand, old):
        if s is not None:
            accs = ", ".join(f"{q} {m['correct']}/{m['n']}" for q, m in s.questions.items())
            print(f"probes {s.version}: {accs}")
    return pr.compare_probes(cand, old)


def exported(run_dir: Path) -> bool:
    return (run_dir / "meta.json").is_file() and (run_dir / "model.onnx").is_file()


def load_metrics(run_dir: Path) -> dict[str, Any] | None:
    f = run_dir / "metrics.json"
    return json.loads(f.read_text()) if f.is_file() else None


def promote(run_dir: Path, artifacts: Path, metrics_dir: Path = METRICS_DIR) -> Path:
    link = artifacts / "current"
    if link.is_symlink() or link.exists():
        link.unlink()
    os.symlink(
        run_dir.resolve().name
        if run_dir.parent.resolve() == artifacts.resolve()
        else run_dir.resolve(),
        link,
    )
    metrics_dir.mkdir(parents=True, exist_ok=True)
    version = json.loads((run_dir / "metrics.json").read_text())["version"]
    shutil.copy2(run_dir / "metrics.json", metrics_dir / f"{version}.json")
    if (run_dir / "meta.json").is_file():
        shutil.copy2(run_dir / "meta.json", metrics_dir / f"{version}.meta.json")
    return link


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="M05 release gate")
    ap.add_argument("candidate", type=Path)
    ap.add_argument("--artifacts", type=Path, default=MODELS_DIR / "artifacts")
    ap.add_argument("--recall-tolerance", type=float, default=0.0)
    ap.add_argument("--promote", action="store_true")
    ap.add_argument("--no-probes", action="store_true", help="skip the probe gate (D-17)")
    ap.add_argument("--probes", type=Path, default=None, help="probe dir (default: shipped)")
    args = ap.parse_args(argv)
    cand = load_metrics(args.candidate)
    if cand is None:
        print(f"no metrics.json in {args.candidate}")
        return 2
    current_dir = args.artifacts / "current"
    current = load_metrics(current_dir) if current_dir.exists() else None
    if current and current.get("version") == cand.get("version"):
        current = None if current_dir.resolve() == args.candidate.resolve() else current
    cfg_file = args.candidate / "train_config.json"
    if current and exported(args.candidate) and exported(current_dir) and cfg_file.is_file():
        # Different versions may have different dev sets: score both on the candidate's.
        dev_paths = json.loads(cfg_file.read_text())["data"]["dev"]
        cand, current = rescore(args.candidate, dev_paths), rescore(current_dir, dev_paths)
        print("rescored both versions on the candidate's dev set")
    result = compare(cand, current, args.recall_tolerance)
    if not args.no_probes and exported(args.candidate):
        served = current_dir if current is not None and exported(current_dir) else None
        probe = probe_gate(args.candidate, served, args.probes)
        for q, ids in probe.regressions.items():
            print(f"probe regressions {q}: {ids}")
        result = GateResult(result.promote and probe.passed, result.reasons + probe.reasons)
    print(("PROMOTE" if result.promote else "REJECT") + ": " + "; ".join(result.reasons))
    if result.promote and args.promote:
        print(f"current -> {promote(args.candidate, args.artifacts)}")
    return 0 if result.promote else 1


if __name__ == "__main__":
    raise SystemExit(main())
