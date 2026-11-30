"""Measure how much text outlets share, on the saved articles. Evidence for the
independence thresholds in storycheck/desk.py.

  python tools/measure_overlap.py

For every pair of full-text articles from DIFFERENT outlets, counts identical long
sentences and five-word overlap, and prints how the pairs are distributed.
"""
from __future__ import annotations

import collections
import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from storycheck.desk import same_source, sentences, shingles  # noqa: E402
from storycheck.news import Corpus  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    c = Corpus.load(ROOT / "evals" / "snapshot.json")
    arts = [a for a in c.articles.values() if a["full_text"]]
    sent = {a["id"]: sentences(a["text"]) for a in arts}
    sh = {a["id"]: shingles(a["text"]) for a in arts}
    by_shared, merged, total = collections.Counter(), collections.Counter(), 0
    rows = []
    for a, b in combinations(arts, 2):
        if a["outlet"] == b["outlet"]:
            continue
        total += 1
        n = len(sent[a["id"]] & sent[b["id"]])
        by_shared[min(n, 6)] += 1
        why = same_source(a, b)
        if why:
            merged[why.split(" ", 1)[1] if why[0].isdigit() else why] += 1
        if n or why:
            x, y = sh[a["id"]], sh[b["id"]]
            j = len(x & y) / len(x | y) if x and y else 0
            rows.append((n, round(j, 2), a["outlet"], b["outlet"], why or "independent", a["title"][:48]))
    print(f"{len(arts)} full-text articles, {total} cross-outlet pairs\n")
    print("identical long sentences shared | pairs")
    for k in sorted(by_shared):
        print(f"  {str(k) + ('+' if k == 6 else ''):<4} {by_shared[k]}")
    print("\npairs counted as one source, by reason:")
    for why, n in merged.most_common():
        print(f"  {n:>3}  {why}")
    print("\nevery pair that shares a sentence or is merged (shared sentences, 5-word overlap):")
    for r in sorted(rows, reverse=True):
        print(f"  {r[0]:>2}  {r[1]:.2f}  {r[2]:<14}{r[3]:<14}{r[4]:<26}{r[5]}")


if __name__ == "__main__":
    main()
