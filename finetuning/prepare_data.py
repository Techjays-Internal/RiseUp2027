"""Week 2 Monday/Wednesday: data quality checks + the held-out split.

Reads the raw JSONL from download_data.py and:
  1. Drops exact-duplicate sentences (kept count is reported).
  2. Drops sentences that are too short to carry sentiment (quality filter).
  3. Splits into train / held_out BEFORE any training happens, stratified by
     label so each split has a similar positive/neutral/negative mix.
  4. Verifies there is zero sentence overlap between train and held_out.

The held-out split is never touched by train.py — only evaluate.py reads it,
and only after training finishes. That ordering (split before training) is
what the playbook asks for ("Set aside a held-out split now, before any
training").
"""

import json
import random
from collections import Counter
from pathlib import Path

RAW_PATH = Path(__file__).parent / "data" / "raw" / "financial_phrasebank_allagree.jsonl"
OUT_DIR = Path(__file__).parent / "data"
TRAIN_PATH = OUT_DIR / "train.jsonl"
HELDOUT_PATH = OUT_DIR / "held_out.jsonl"
REPORT_PATH = OUT_DIR / "PREP_REPORT.json"

MIN_SENTENCE_CHARS = 20  # below this, there's rarely enough context for real sentiment
HELD_OUT_FRACTION = 0.15
SEED = 13  # fixed, not random.random() — reruns must reproduce the same split


def load_rows() -> list[dict]:
    with RAW_PATH.open() as f:
        return [json.loads(line) for line in f if line.strip()]


def dedupe(rows: list[dict]) -> tuple[list[dict], int]:
    seen = set()
    out = []
    for r in rows:
        key = r["sentence"].strip().lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out, len(rows) - len(out)


def filter_quality(rows: list[dict]) -> tuple[list[dict], int]:
    kept = [r for r in rows if len(r["sentence"]) >= MIN_SENTENCE_CHARS]
    return kept, len(rows) - len(kept)


def stratified_split(rows: list[dict], held_out_fraction: float, seed: int):
    rng = random.Random(seed)
    by_label: dict[str, list[dict]] = {}
    for r in rows:
        by_label.setdefault(r["label"], []).append(r)

    train, held_out = [], []
    for label, group in by_label.items():
        rng.shuffle(group)
        n_held = max(1, round(len(group) * held_out_fraction))
        held_out.extend(group[:n_held])
        train.extend(group[n_held:])

    rng.shuffle(train)
    rng.shuffle(held_out)
    return train, held_out


def main() -> None:
    rows = load_rows()
    n_raw = len(rows)

    rows, n_dupes = dedupe(rows)
    rows, n_short = filter_quality(rows)

    train, held_out = stratified_split(rows, HELD_OUT_FRACTION, SEED)

    train_sentences = {r["sentence"] for r in train}
    held_out_sentences = {r["sentence"] for r in held_out}
    overlap = train_sentences & held_out_sentences
    assert not overlap, f"train/held_out overlap: {len(overlap)} sentences — split is broken"

    with TRAIN_PATH.open("w") as f:
        for r in train:
            f.write(json.dumps(r) + "\n")
    with HELDOUT_PATH.open("w") as f:
        for r in held_out:
            f.write(json.dumps(r) + "\n")

    report = {
        "n_raw": n_raw,
        "n_exact_duplicates_dropped": n_dupes,
        "n_too_short_dropped": n_short,
        "n_after_cleaning": len(rows),
        "n_train": len(train),
        "n_held_out": len(held_out),
        "train_label_counts": dict(Counter(r["label"] for r in train)),
        "held_out_label_counts": dict(Counter(r["label"] for r in held_out)),
        "overlap_check": "passed (0 shared sentences)",
        "held_out_fraction_target": HELD_OUT_FRACTION,
        "split_seed": SEED,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2))

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
