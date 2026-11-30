"""Run every labelled deal several times and measure how stable the results are.

One run tells you little, because model output varies between calls. This script runs
each deal N times with the same engine and reports, per deal:
  * accuracy against the human labels, for each run (min / mean / max)
  * for each labelled commitment, how many runs got it right
  * any high-risk label (expected conflict or unsupported) missed in some runs

    python3 -m eval.repeat_runs --runs 5 --engine claude --out output/repeat
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
import traceback
from pathlib import Path

from gapfinder import evaluate, pipeline

ROOT = Path(__file__).resolve().parent.parent
HIGH_RISK = {"conflict", "unsupported"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--engine", choices=["claude", "offline"], default="claude")
    parser.add_argument("--out", type=Path, default=ROOT / "output" / "repeat")
    parser.add_argument("--only", help="deal alias to run, e.g. harbor_health (default: all)")
    args = parser.parse_args(argv)

    cats = json.loads((ROOT / "config" / "categories.json").read_text(encoding="utf-8"))
    reality = json.loads((ROOT / "config" / "reality_base.json").read_text(encoding="utf-8"))
    summary = {"engine": args.engine, "runs_per_deal": args.runs, "deals": {}}

    for labels_path in sorted((ROOT / "eval").glob("labels_*.json")):
        alias = labels_path.stem.removeprefix("labels_")
        if args.only and alias != args.only:
            continue
        labels = json.loads(labels_path.read_text(encoding="utf-8"))
        docs = pipeline.load_documents(ROOT / "samples" / alias)
        deal_out = args.out / alias
        deal_out.mkdir(parents=True, exist_ok=True)

        per_run, errors = [], []
        per_label: dict[str, list[str]] = {l["match"]: [] for l in labels}
        for i in range(1, args.runs + 1):
            started = time.time()
            try:
                result = pipeline.run(docs, cats, reality, args.engine)
            except Exception as exc:  # keep going; a failed run is part of the picture
                errors.append(f"run {i}: {exc.__class__.__name__}: {str(exc)[:200]}")
                print(f"[{alias}] run {i} FAILED: {errors[-1]}", flush=True)
                continue
            (deal_out / f"run{i}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
            score = evaluate.evaluate(result, labels)
            per_run.append({"run": i, "accuracy_pct": score["accuracy_pct"],
                            "commitments": result["totals"]["commitments"],
                            "not_extracted": score["missing_from_extraction"],
                            "seconds": round(time.time() - started)})
            for row in score["rows"]:
                per_label[row["match"]].append(row["got"] if not row["ok"] else "ok")
            for m in score["missing_from_extraction"]:
                per_label[m].append("not extracted")
            print(f"[{alias}] run {i}: accuracy {score['accuracy_pct']}%, "
                  f"{result['totals']['commitments']} commitments, "
                  f"{len(score['missing_from_extraction'])} not extracted", flush=True)

        accs = [r["accuracy_pct"] for r in per_run if r["accuracy_pct"] is not None]
        stability = {}
        for label in labels:
            outcomes = per_label[label["match"]]
            correct = sum(1 for o in outcomes if o == "ok")
            stability[label["match"]] = {
                "expected": label["expected"], "correct_runs": correct, "runs": len(outcomes),
                "high_risk": label["expected"] in HIGH_RISK,
            }
        summary["deals"][alias] = {
            "accuracy_min": min(accs) if accs else None,
            "accuracy_mean": round(statistics.mean(accs), 1) if accs else None,
            "accuracy_max": max(accs) if accs else None,
            "runs_completed": len(per_run),
            "errors": errors,
            "per_run": per_run,
            "labels": stability,
        }

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\nDONE. Summary written to", args.out / "summary.json", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise
