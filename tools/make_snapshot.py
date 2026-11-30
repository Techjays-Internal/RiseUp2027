"""Save today's articles to evals/snapshot.json so evals are repeatable.

  python tools/make_snapshot.py

Fetches every feed, then every article page (up to PER_OUTLET per outlet), and prints the
stories that several outlets cover, to help choose eval topics.
"""
from __future__ import annotations

import collections
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from storycheck.news import Corpus, terms  # noqa: E402

PER_OUTLET = 30
OUT = Path(__file__).resolve().parent.parent / "evals" / "snapshot.json"


def main() -> None:
    corpus = Corpus.live()
    keep, per = {}, collections.Counter()
    for aid, a in corpus.articles.items():
        if per[a["outlet"]] < PER_OUTLET:
            per[a["outlet"]] += 1
            keep[aid] = a
    corpus.articles = keep
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(corpus.read, list(keep)))
    OUT.parent.mkdir(exist_ok=True)
    corpus.save(OUT)
    full = sum(a["full_text"] for a in keep.values())
    print(f"saved {len(keep)} articles ({full} with full text) from {len(per)} outlets to {OUT}")
    print("feeds unavailable:", corpus.failures or "none")
    words = collections.defaultdict(set)
    for a in keep.values():
        for t in set(terms(a["title"])):
            words[t].add(a["outlet"])
    common = sorted(words.items(), key=lambda kv: -len(kv[1]))[:45]
    print("title words by number of outlets:", ", ".join(f"{w}({len(o)})" for w, o in common))


if __name__ == "__main__":
    main()
