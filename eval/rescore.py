"""Rescore saved runs against the labels without calling any model.

    python3 -m eval.rescore output/repeat_step2 output/repeat_step1 output/repeat
Prints overall accuracy, label stability and missed-extraction counts for each folder.
"""
import json
import statistics
import sys
from pathlib import Path

from gapfinder import evaluate

ROOT = Path(__file__).resolve().parent.parent
HIGH_RISK = {"conflict", "unsupported"}


def rescore(folder: Path) -> dict:
    accs, stable, total, never, not_ext, runs_total = [], 0, 0, 0, [], 0
    per_deal = {}
    for labels_path in sorted((ROOT / "eval").glob("labels_*.json")):
        alias = labels_path.stem.removeprefix("labels_")
        run_files = sorted((folder / alias).glob("run*.json")) if (folder / alias).exists() else []
        if not run_files:
            continue
        labels = json.loads(labels_path.read_text(encoding="utf-8"))
        deal_accs = []
        per_label = {l["match"]: [] for l in labels}
        for rf in run_files:
            res = json.loads(rf.read_text(encoding="utf-8"))
            sc = evaluate.evaluate(res, labels)
            deal_accs.append(sc["accuracy_pct"])
            not_ext.append(len(sc["missing_from_extraction"]))
            for row in sc["rows"]:
                per_label[row["match"]].append(row["ok"])
            for m in sc["missing_from_extraction"]:
                per_label[m].append(False)
        for outcomes in per_label.values():
            total += 1
            if outcomes and all(outcomes):
                stable += 1
            if outcomes and not any(outcomes):
                never += 1
        accs.extend(deal_accs)
        per_deal[alias] = round(statistics.mean(a for a in deal_accs if a is not None), 1)
        runs_total += len(run_files)
    return {"per_deal": per_deal, "overall": round(statistics.mean(per_deal.values()), 1) if per_deal else None,
            "stable": f"{stable}/{total}", "never_correct": never,
            "avg_not_extracted": round(statistics.mean(not_ext), 1) if not_ext else None, "runs": runs_total}


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(Path(arg).name, json.dumps(rescore(Path(arg)), indent=1))
