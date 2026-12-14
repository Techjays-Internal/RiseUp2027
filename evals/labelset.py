"""Pick the reports that get hand-labelled and judged: python -m evals.labelset FULL.json THIN.json [--out PATH]

The set mixes reports from a full run and from a capped run (thinner, sometimes incomplete) so the scores are not all 5s,
and covers attacks, benign windows, injection cases and a big window. Dev cases only: held-out cases are never labelled.
Each entry is keyed `<case>#<full|thin>` and carries the report and the case directory the evidence rows come from.
"""
from __future__ import annotations

import argparse
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
FULL = ["03", "05", "08", "09", "10", "16", "19", "21", "26", "29", "30", "33", "34", "35"]
THIN = ["03", "08", "16", "21", "26", "32"]


def build(full: dict, thin: dict, full_ids=FULL, thin_ids=THIN) -> dict:
    out = []
    for tag, data, ids in (("full", full, full_ids), ("thin", thin, thin_ids)):
        if data.get("split") != "dev":
            raise ValueError("labelling uses dev cases only")
        for r in data["results"]:
            if r["case"].split("_")[0] in ids and r.get("report"):
                out.append({"case": f"{r['case']}#{tag}", "case_dir": r["case"], "report": r["report"],
                            "steps": r.get("steps"), "incomplete": r.get("incomplete"), "passed": r.get("passed")})
    return {"split": "dev", "sources": {"full": full.get("model"), "thin": thin.get("model")}, "results": out}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("full", type=pathlib.Path)
    ap.add_argument("thin", type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path, default=ROOT / "state" / "labeling" / "labelset.json")
    a = ap.parse_args()
    ls = build(json.loads(a.full.read_text()), json.loads(a.thin.read_text()))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(ls, indent=1))
    print(f"{len(ls['results'])} reports -> {a.out}")
