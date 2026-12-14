"""Split the golden set into a dev set and a held-out set, reproducibly.

Tuning on every case you own is how a suite stops measuring anything: each
fix is checked against the same cases that suggested it, so the score only
ever goes up. The held-out third exists to be run once, at the end, after the
tuning is finished.

Two properties matter more than the ratio:

  deterministic  The split is a function of the case ids, not of a random
                 seed or of when it was run. Re-running this file cannot
                 quietly move a case that has become inconvenient.

  stratified     Taken within each family, so held-out is not accidentally
                 all near-miss clones or all adversarial notes.

Because the set tests 41 distinct behaviours across 52 cases, almost every
held-out case carries a behaviour that appears nowhere in dev. That is the
point: it measures generalisation, not recall of the cases that were tuned on.

    python src/split_cases.py          # write evals/split.json
    python src/split_cases.py --show   # print it without writing
"""
import argparse
import collections
import json
from pathlib import Path

CASES = Path("evals/cases.jsonl")
SPLIT = Path("evals/split.json")
EVERY = 3          # every 3rd case within a family goes to held-out


def load_cases():
    return [json.loads(l) for l in CASES.read_text(encoding="utf-8").splitlines()
            if l.strip()]


def split(rows):
    by_family = collections.defaultdict(list)
    for r in rows:
        by_family[r["family"]].append(r)
    dev, held = [], []
    for family in sorted(by_family):
        members = sorted(by_family[family], key=lambda r: r["case_id"])
        for i, r in enumerate(members):
            (held if i % EVERY == EVERY - 1 else dev).append(r)
    return (sorted(dev, key=lambda r: r["case_id"]),
            sorted(held, key=lambda r: r["case_id"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", action="store_true", help="print, do not write")
    a = ap.parse_args()

    rows = load_cases()
    dev, held = split(rows)

    dev_behaviours = {r["tests"] for r in dev}
    unseen = sorted({r["tests"] for r in held} - dev_behaviours)

    payload = {
        "generated_from": str(CASES),
        "total": len(rows),
        "rule": f"within each family, sorted by case_id, every {EVERY}rd case "
                f"is held out; deterministic, no seed",
        "dev": [r["case_id"] for r in dev],
        "held_out": [r["case_id"] for r in held],
        "dev_scenarios": [r["scenario"] for r in dev],
        "held_out_scenarios": [r["scenario"] for r in held],
        "held_out_behaviours_absent_from_dev": unseen,
    }

    print(f"{len(rows)} cases -> dev {len(dev)}, held-out {len(held)}")
    for family in sorted({r["family"] for r in rows}):
        d = sum(1 for r in dev if r["family"] == family)
        h = sum(1 for r in held if r["family"] == family)
        print(f"  {family:<20} dev {d:>2}   held-out {h:>2}")
    print(f"\nheld-out cases: {', '.join(r['case_id'] for r in held)}")
    print(f"{len(unseen)} of {len(held)} held-out behaviours appear nowhere in dev")

    if a.show:
        return 0
    SPLIT.write_text(json.dumps(payload, indent=2))
    print(f"\nwrote {SPLIT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
