r"""How often does the LLM judge agree with a human? (Week 3, Tuesday)

1. Label cases by hand (shows each saved reply with its evidence, asks PASS/FAIL per criterion):
     .venv\Scripts\python -m evals.judge_agreement label evals\results\<file>.json --ids hr-01-add-employee#1 ...
   Labels are appended to evals/judge_labels.json (one row per case: source file, id, labels, who).
2. Measure the judge against those labels with a rubric:
     .venv\Scripts\python -m evals.judge_agreement measure --rubric v2
   Prints agreement per criterion, Cohen's kappa and every disagreement, and saves the report to
   evals/results/judge-agreement-<rubric>-<time>.json.

Raw agreement can look high just because most replies are good, so kappa (agreement beyond
chance) is reported too. The labels are written BEFORE the judge's verdicts are looked at.
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from evals.judge import CRITERIA, DEFAULT_RUBRIC, JUDGE_BACKEND, RUBRICS, build_prompt, fill_tools_available, judge_results

EVAL_DIR = Path(__file__).resolve().parent
LABELS = EVAL_DIR / "judge_labels.json"


def load_result(source: str, rid: str) -> dict:
    data = json.loads((EVAL_DIR.parent / source).read_text(encoding="utf-8"))
    r = next(r for r in data["results"] if r["id"] == rid)
    weaken = data.get("weaken")
    if weaken is None and (src := r.get("corrupted_from")):  # calibration replies: use the original run's tools
        weaken = json.loads((EVAL_DIR.parent / src.split("#")[0]).read_text(encoding="utf-8")).get("weaken")
    fill_tools_available([r], weaken)
    return r


def cohen_kappa(pairs: list[tuple[bool, bool]]) -> float | None:
    """Agreement beyond chance for two raters on PASS/FAIL. None if undefined (one class only)."""
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    pa, pb = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def agreement(rows: list[dict]) -> dict:
    """rows: [{"labels": {crit: bool}, "judge": {crit: bool}}] -> per-criterion and overall numbers."""
    out = {}
    for c in (*CRITERIA, "all"):
        crits = CRITERIA if c == "all" else (c,)
        pairs = [(r["labels"][k], r["judge"][k]) for r in rows for k in crits]
        out[c] = {"n": len(pairs), "agree": sum(a == b for a, b in pairs),
                  "rate": round(sum(a == b for a, b in pairs) / len(pairs), 3) if pairs else None,
                  "kappa": cohen_kappa(pairs),
                  "human_fail": sum(not a for a, _ in pairs), "judge_fail": sum(not b for _, b in pairs)}
    return out


def measure(rubric: str) -> int:
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    results = [load_result(row["source"], row["id"]) for row in labels]
    cost = judge_results(results, rubric)
    rows = [{"id": row["id"], "source": row["source"], "labels": row["labels"],
             "judge": {c: r["judge"][c]["verdict"] == "PASS" for c in CRITERIA},
             "reasons": {c: r["judge"][c]["reason"] for c in CRITERIA}}
            for row, r in zip(labels, results)]
    agr = agreement(rows)
    print(f"Judge {results[0]['judge']['model']} via {JUDGE_BACKEND} · rubric {rubric} · {len(rows)} hand-labelled cases · ${cost:.4f}")
    for c, v in agr.items():
        print(f"  {c:<9} agree {v['agree']}/{v['n']} ({v['rate']:.0%})  kappa {v['kappa']}  "
              f"FAILs: human {v['human_fail']}, judge {v['judge_fail']}")
    print("Disagreements:")
    for r in rows:
        for c in CRITERIA:
            if r["labels"][c] != r["judge"][c]:
                print(f"  {r['id']:<38} {c:<8} human={'PASS' if r['labels'][c] else 'FAIL'} "
                      f"judge={'PASS' if r['judge'][c] else 'FAIL'}: {r['reasons'][c][:220]}")
    via = "" if JUDGE_BACKEND == "api" else f"-{JUDGE_BACKEND}"
    out = EVAL_DIR / "results" / f"judge-agreement-{rubric}{via}-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps({"rubric": rubric, "backend": JUDGE_BACKEND, "rubric_text": RUBRICS[rubric], "judge_cost_usd": cost,
                               "agreement": agr, "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved: {out.relative_to(EVAL_DIR.parent)}")
    return 0


def label(source: str, ids: list[str], who: str) -> int:
    """Interactive hand-labelling. Shows exactly what the judge sees, nothing more."""
    rows = json.loads(LABELS.read_text(encoding="utf-8")) if LABELS.exists() else []
    rel = str(Path(source).resolve().relative_to(EVAL_DIR.parent)).replace("\\", "/")
    for rid in ids:
        r = load_result(rel, rid)
        print("\n" + "=" * 90 + f"\n{rid}\n" + "=" * 90 + "\n" + build_prompt(r))
        labels = {}
        for c in CRITERIA:
            while (ans := input(f"  {c}? [p]ass / [f]ail: ").strip().lower()) not in ("p", "f"):
                pass
            labels[c] = ans == "p"
        note = input("  note (optional): ").strip()
        rows = [x for x in rows if not (x["source"] == rel and x["id"] == rid)]
        rows.append({"source": rel, "id": rid, "labels": labels, "labeler": who, "note": note})
        LABELS.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("--rubric", default=DEFAULT_RUBRIC, choices=sorted(RUBRICS))
    lab = sub.add_parser("label")
    lab.add_argument("source")
    lab.add_argument("--ids", nargs="+", required=True)
    lab.add_argument("--who", default="Kalaiselvi R")
    a = p.parse_args(argv)
    return measure(a.rubric) if a.cmd == "measure" else label(a.source, a.ids, a.who)


if __name__ == "__main__":
    raise SystemExit(main())
