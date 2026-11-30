"""Which outlets give full article text? Run before trusting "single-source" results.

  python tools/check_sources.py

For each outlet: feed reachable, items found, and for 3 sample articles whether the page
(or the feed itself) yields a real article body.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from storycheck.news import Corpus  # noqa: E402
from storycheck.outlets import OUTLETS  # noqa: E402


def main() -> None:
    corpus = Corpus.live()
    failed = {f["outlet"]: f["error"] for f in corpus.failures}
    print(f"{'outlet':<15}{'items':>6}{'full text':>11}{'avg chars':>11}  wire / note")
    for key in OUTLETS:
        arts = [a for a in corpus.articles.values() if a["outlet"] == key]
        sample = arts[:3]
        full, chars, wires = 0, 0, set()
        for a in sample:
            r = corpus.read(a["id"])
            full += bool(r["full_text"])
            chars += len(r["text"])
            if r["wire"]:
                wires.add(r["wire"])
        avg = chars // len(sample) if sample else 0
        note = failed.get(key, "") or ", ".join(sorted(wires))
        print(f"{key:<15}{len(arts):>6}{f'{full}/{len(sample)}':>11}{avg:>11}  {note}")


if __name__ == "__main__":
    main()
