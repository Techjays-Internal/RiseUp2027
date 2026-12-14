"""How closely two sets of report-quality scores agree: python -m evals.agreement A.json B.json

Each file is {"scores": {case: {clarity, actionability, consistency}}} (a judge output or a labels file). Reports the share
of scores that match exactly and the share within one point, per item and overall, on the cases both files scored.
"""
from __future__ import annotations

import json
import pathlib
import sys

ITEMS = ("clarity", "actionability", "consistency")


def compare(a: dict, b: dict) -> dict:
    paired = sorted(set(a) & set(b))
    items, hits, total = {}, 0, 0
    for k in ITEMS:
        pairs = [(a[c][k], b[c][k]) for c in paired if a[c].get(k) is not None and b[c].get(k) is not None]
        n = len(pairs)
        within = sum(1 for x, y in pairs if abs(x - y) <= 1)
        hits, total = hits + within, total + n
        items[k] = {"n": n, "exact": round(sum(1 for x, y in pairs if x == y) / n, 3) if n else None,
                    "within_one": round(within / n, 3) if n else None,
                    "mean_abs_diff": round(sum(abs(x - y) for x, y in pairs) / n, 3) if n else None}
    return {"paired_cases": len(paired), "items": items, "overall_within_one": round(hits / total, 3) if total else None}


def load(path: str | pathlib.Path) -> dict:
    return json.loads(pathlib.Path(path).read_text())["scores"]


if __name__ == "__main__":
    r = compare(load(sys.argv[1]), load(sys.argv[2]))
    print(json.dumps(r, indent=2))
