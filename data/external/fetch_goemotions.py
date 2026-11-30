"""Fetch GoEmotions (Apache-2.0) and build the fixed-seed emotion-read eval sample.

    .venv/bin/python data/external/fetch_goemotions.py            # download + build sample
    .venv/bin/python data/external/fetch_goemotions.py --per-class 14 --seed 20261204

Downloads the filtered splits (train/dev/test.tsv, emotions.txt) from the
google-research monorepo at a pinned commit into data/external/goemotions/raw/
(gitignored), fails if any file's sha256 differs from the pinned value, then writes data/external/goemotions/eval_sample.jsonl:
single-label items from test.tsv only, mapped to our 6 classes, balanced, sorted
by id before a seeded shuffle, interleaved by class so `--limit N` stays balanced.
Stdlib only. Licence and mapping rationale: data/external/README.md.
"""

import argparse
import hashlib
import json
import random
import urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "goemotions"
RAW = OUT / "raw"
COMMIT = "7951440944924ac61b6e2f9a2a3c715834005c40"  # latest commit touching goemotions/data, 2026-04-14
BASE = f"https://raw.githubusercontent.com/google-research/google-research/{COMMIT}/goemotions/data"
FILES = ["train.tsv", "dev.tsv", "test.tsv", "emotions.txt"]
SHA256 = {  # recorded on first fetch, 2026-12-04
    "train.tsv": "1c254a142be5c00e80d819b9ae1bbd36d94b2eeb8f4b1271846508d57e57d9c5",
    "dev.tsv": "575489c079c9de1097062a01738f998590d6b7ead66dd1c9fd1d2ba01fd8bc62",
    "test.tsv": "0587b2dd8b27b97352adbfc3fb083d46005c8946657fdc2b1ca8b1cc7f1f8be4",
    "emotions.txt": "45c3ef86782d2a4d7fedcd6d8c111aa0d0e94720689bd164fac94fefb4495a89",
}

# GoEmotions label -> our EmotionRead.emotion. Every other label is dropped (README lists why).
MAPPING = {
    "neutral": "neutral",
    "confusion": "confused",
    "nervousness": "anxious",
    "fear": "anxious",
    "annoyance": "frustrated",
    "anger": "angry",
    "joy": "happy",
    "gratitude": "happy",
}
CLASSES = ["neutral", "confused", "anxious", "frustrated", "angry", "happy"]


def fetch() -> dict[str, str]:
    RAW.mkdir(parents=True, exist_ok=True)
    sums = {}
    for name in FILES:
        dest = RAW / name
        if not dest.exists():
            print(f"downloading {name}")
            with urllib.request.urlopen(f"{BASE}/{name}", timeout=60) as r:
                dest.write_bytes(r.read())
        sums[name] = hashlib.sha256(dest.read_bytes()).hexdigest()
        if sums[name] != SHA256[name]:
            raise SystemExit(f"sha256 mismatch for {name}: {sums[name]} (expected {SHA256[name]}); delete raw/ and re-fetch")
    (RAW / "SHA256SUMS.json").write_text(json.dumps({"commit": COMMIT, "sha256": sums}, indent=2) + "\n")
    return sums


def load(split: str) -> list[dict]:
    """Rows of a split: text, label names, comment id. Files have no header row."""
    names = (RAW / "emotions.txt").read_text().split()
    rows = []
    for line in (RAW / f"{split}.tsv").read_text(encoding="utf-8").splitlines():
        text, ids, cid = line.split("\t")
        rows.append({"id": cid, "text": text, "labels": [names[int(i)] for i in ids.split(",")], "split": split})
    return rows


def single_label_mapped(rows: list[dict]) -> dict[str, list[dict]]:
    by_class = defaultdict(list)
    for r in rows:
        if len(r["labels"]) == 1 and r["labels"][0] in MAPPING:
            by_class[MAPPING[r["labels"][0]]].append(r)
    return by_class


def build_sample(per_class: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    pools = single_label_mapped(load("test"))
    picked = {}
    for c in CLASSES:
        pool = sorted(pools[c], key=lambda r: r["id"])
        if c == "anxious":  # prefer nervousness (worry) over fear; fill from fear only if short
            nerv = [r for r in pool if r["labels"] == ["nervousness"]]
            fear = [r for r in pool if r["labels"] == ["fear"]]
            rng.shuffle(nerv)
            rng.shuffle(fear)
            chosen = (nerv + fear)[:per_class]
        else:
            rng.shuffle(pool)
            chosen = pool[:per_class]
        if len(chosen) < per_class:
            raise SystemExit(f"class {c}: only {len(chosen)} single-label test rows")
        picked[c] = chosen
    sample = []
    for i in range(per_class):  # interleave so any prefix is balanced
        for c in CLASSES:
            r = picked[c][i]
            sample.append({"id": r["id"], "text": r["text"], "gold": c, "source_label": r["labels"][0], "split": "test"})
    return sample


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-class", type=int, default=14)
    ap.add_argument("--seed", type=int, default=20261204)
    args = ap.parse_args()
    sums = fetch()
    print("sha256:", json.dumps(sums, indent=1))
    for split in ("train", "dev", "test"):
        pools = single_label_mapped(load(split))
        print(split, "single-label mapped counts:", {c: len(pools[c]) for c in CLASSES})
    sample = build_sample(args.per_class, args.seed)
    path = OUT / "eval_sample.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in sample))
    print(f"wrote {len(sample)} items to {path.relative_to(HERE.parents[1])}")


if __name__ == "__main__":
    main()
