"""Download banking77 at a pinned commit, check it, and write the splits. Standard library only, so
it runs from a fresh clone on any laptop. The held-out set is the dataset's own test split and is
fixed here, before any training.

Checks (written to data/checks.json and data/CHECKS.md):
  - empty or malformed rows, unknown labels
  - exact duplicates inside train (after normalising case and whitespace): dropped
  - train/test overlap (same normalised text): dropped from train, never from test
  - label distribution per split

Usage: python pipeline/data_prep.py [--out data]
"""
import argparse, collections, csv, hashlib, io, json, pathlib, random, re, urllib.request

REPO = "PolyAI-LDN/task-specific-datasets"
COMMIT = "57ec275d8078af65b7731c2a98be812d844a6d6b"  # pinned 2026-12-11
BASE = f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/banking_data"
LICENCE = "CC-BY-4.0 (Casanueva et al. 2020, 'Efficient Intent Detection with Dual Sentence Encoders')"
SEED = 42
VAL_FRACTION = 0.1


def fetch(name):
    with urllib.request.urlopen(f"{BASE}/{name}", timeout=60) as r:
        return r.read()


def norm(text):
    return re.sub(r"\s+", " ", text.strip().lower())


def read_csv(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    out = pathlib.Path(ap.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)

    labels = sorted(json.loads(fetch("categories.json")))
    label_set = set(labels)
    raw_train, raw_test = read_csv(fetch("train.csv")), read_csv(fetch("test.csv"))

    checks = {"source": f"https://github.com/{REPO}/tree/{COMMIT}/banking_data", "commit": COMMIT,
              "licence": LICENCE, "labels": len(labels), "raw": {"train": len(raw_train), "test": len(raw_test)}}

    def clean(rows, split):
        kept, bad = [], collections.Counter()
        for r in rows:
            text, label = (r.get("text") or "").strip(), (r.get("category") or "").strip()
            if not text:
                bad["empty_text"] += 1
            elif label not in label_set:
                bad["unknown_label"] += 1
            else:
                kept.append({"text": text, "label": label})
        checks.setdefault("dropped", {})[split] = dict(bad)
        return kept

    train, test = clean(raw_train, "train"), clean(raw_test, "test")

    # Duplicates inside train.
    seen, dedup = set(), []
    for r in train:
        k = norm(r["text"])
        if k not in seen:
            seen.add(k)
            dedup.append(r)
    checks["train_duplicates_dropped"] = len(train) - len(dedup)

    # Duplicates inside test are reported, not dropped: the held-out set stays as published.
    test_keys = collections.Counter(norm(r["text"]) for r in test)
    checks["test_duplicates_reported"] = sum(c - 1 for c in test_keys.values() if c > 1)

    # Leakage: anything in train that also appears in test leaves train.
    no_leak = [r for r in dedup if norm(r["text"]) not in test_keys]
    checks["train_test_overlap_dropped"] = len(dedup) - len(no_leak)

    # Conflicting labels: same text, different intents.
    by_text = collections.defaultdict(set)
    for r in no_leak:
        by_text[norm(r["text"])].add(r["label"])
    checks["train_conflicting_labels"] = sum(1 for v in by_text.values() if len(v) > 1)

    # Stratified train/val split, seeded.
    rng = random.Random(SEED)
    by_label = collections.defaultdict(list)
    for r in no_leak:
        by_label[r["label"]].append(r)
    tr, va = [], []
    for label in labels:
        rows = by_label[label]
        rng.shuffle(rows)
        n_val = max(1, round(len(rows) * VAL_FRACTION))
        va += rows[:n_val]
        tr += rows[n_val:]
    rng.shuffle(tr)
    rng.shuffle(va)

    splits = {"train": tr, "val": va, "test": test}
    for name, rows in splits.items():
        with (out / f"{name}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
            for i, r in enumerate(rows):
                f.write(json.dumps({"id": f"{name}-{i:05d}", **r}, ensure_ascii=False) + "\n")
    (out / "labels.json").write_text(json.dumps(labels, indent=1) + "\n", encoding="utf-8")

    checks["final"] = {k: len(v) for k, v in splits.items()}
    dist = {k: collections.Counter(r["label"] for r in v) for k, v in splits.items()}
    checks["per_label_min_max"] = {k: [min(d.values()), max(d.values())] for k, d in dist.items()}
    checks["sha256"] = {p.name: sha256(p) for p in sorted(out.glob("*.json*")) if p.name != "checks.json"}
    checks["seed"], checks["val_fraction"] = SEED, VAL_FRACTION
    (out / "checks.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")

    md = ["# Data checks: banking77", "",
          f"Source: {checks['source']}  ", f"Licence: {LICENCE}  ",
          "Held-out set: the published test split, unchanged, fixed before any training.", "",
          "| Check | Result |", "|---|---|",
          f"| Raw rows (train / test) | {len(raw_train)} / {len(raw_test)} |",
          f"| Dropped as malformed | {checks['dropped']} |",
          f"| Duplicates dropped from train | {checks['train_duplicates_dropped']} |",
          f"| Duplicates inside test (reported, kept) | {checks['test_duplicates_reported']} |",
          f"| Train rows dropped for overlapping test | {checks['train_test_overlap_dropped']} |",
          f"| Train texts with conflicting labels | {checks['train_conflicting_labels']} |",
          f"| Final train / val / test | {len(tr)} / {len(va)} / {len(test)} |",
          f"| Rows per label, min-max (train, val, test) | {checks['per_label_min_max']['train']}, {checks['per_label_min_max']['val']}, {checks['per_label_min_max']['test']} |",
          "", "File hashes are in `checks.json`; a rerun must reproduce them."]
    (out / "CHECKS.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(checks["final"]), "->", out)


if __name__ == "__main__":
    main()
