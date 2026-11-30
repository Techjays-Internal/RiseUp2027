"""Measure the pipeline against human labels.

Labels file (JSON), one entry per commitment you judged yourself:
    [{"match": "Native iOS and Android", "expected": "unsupported"}, ...]

"match" is a phrase that must appear in exactly one extracted commitment's text.

    python3 -m gapfinder.evaluate samples/northwind eval/labels_northwind.json --engine offline
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import pipeline

ROOT = Path(__file__).resolve().parent.parent


def evaluate(result: dict, labels: list[dict]) -> dict:
    rows, correct, missing = [], 0, []
    for label in labels:
        # Match the restated text or the exact source quote, so a paraphrase is not counted as a miss
        needle = label["match"].lower()
        hits = [c for c in result["commitments"]
                if needle in (c["text"] + " " + (c.get("source_quote") or "")).lower()]
        if not hits:
            missing.append(label["match"])
            continue
        got = hits[0]["status"]
        ok = got == label["expected"]
        correct += ok
        rows.append({"match": label["match"], "expected": label["expected"], "got": got, "ok": ok})
    scored = len(rows)
    return {
        "labelled": len(labels),
        "scored": scored,
        "missing_from_extraction": missing,   # recall problem: the tool never saw this commitment
        "accuracy_pct": round(100 * correct / scored) if scored else None,
        "rows": rows,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Score the gap finder against human labels")
    parser.add_argument("folder", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("--engine", choices=["auto", "claude", "offline", "manual"], default="offline")
    parser.add_argument("--out", type=Path, default=None,
                        help="state folder for manual mode (required with --engine manual)")
    args = parser.parse_args(argv)
    if args.engine == "manual" and args.out is None:
        parser.error("--engine manual needs --out <folder>")

    cats = json.loads((ROOT / "config" / "categories.json").read_text(encoding="utf-8"))
    reality = json.loads((ROOT / "config" / "reality_base.json").read_text(encoding="utf-8"))
    docs = pipeline.load_documents(args.folder)
    try:
        result = pipeline.run(docs, cats, reality, args.engine, out_dir=args.out)
    except pipeline.ManualPending as waiting:
        print(waiting)
        return 0
    labels = json.loads(args.labels.read_text(encoding="utf-8"))
    score = evaluate(result, labels)

    print(f"Engine: {result['engine']}")
    print(f"Labelled: {score['labelled']}  scored: {score['scored']}  accuracy: {score['accuracy_pct']}%")
    for r in score["rows"]:
        mark = "ok  " if r["ok"] else "MISS"
        print(f"  {mark} {r['match'][:45]:45} expected={r['expected']:<12} got={r['got']}")
    if score["missing_from_extraction"]:
        print("Not extracted at all:", ", ".join(score["missing_from_extraction"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
