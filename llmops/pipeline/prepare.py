"""Step 2: prepare the Week 2 data.

Main set: zeroshot/twitter-financial-news-sentiment (MIT): finance tweets/headlines labelled
0 = bearish, 1 = bullish, 2 = neutral (dataset card).
Second test set (different source): the FiQA 2018 rows of TimKoornstra/financial-tweets-sentiment
(MIT collection; its own mapping is 0 = neutral, 1 = bullish, 2 = bearish). The original FiQA card
(TheFinAI/fiqa-sentiment-classification, MIT) needs a Hugging Face login, the collection does not.

Checks done here:
- label mapping: the collection also contains the zeroshot rows, so both mappings are cross-checked
  on the same texts;
- duplicates: exact and near duplicates (same normalised text) are removed inside each split, and
  any test or FiQA text that also appears in training data is removed (no leakage);
- class counts and the majority-class share, written to data/manifest.json.

Writes chat-format JSONL to llmops/data/{train,valid,test,fiqa}.jsonl (git-ignored) and
llmops/data/manifest.json (tracked: revisions, counts and sha256 of every split).

Both datasets are pinned to the Hugging Face commits the published results were produced from, so a
fresh run gives byte-identical splits (check the sha256 values in data/manifest.json).

  python prepare.py              # pinned revisions (default)
  python prepare.py --latest     # newest revisions instead (results will no longer match)
"""
from __future__ import annotations

import argparse
import collections
import json
import random

from datasets import load_dataset
from huggingface_hub import HfApi

from common import DATA, LABELS, chat_example, normalize, sha256, write_jsonl

MAIN = "zeroshot/twitter-financial-news-sentiment"
COLLECTION = "TimKoornstra/financial-tweets-sentiment"
FIQA_URL = "https://huggingface.co/datasets/ChanceFocus/fiqa-sentiment-classification"
# Hugging Face dataset commits used for the published results (data/manifest.json "sources").
REVISIONS = {
    MAIN: "ccbe24de388e287beb92dd393a335c376b350ac3",
    COLLECTION: "bba602698fd6f18226f6404fd8fb637ef67fa1eb",
}
MAIN_LABELS = {0: "bearish", 1: "bullish", 2: "neutral"}
COLLECTION_LABELS = {0: "neutral", 1: "bullish", 2: "bearish"}
SEED, N_TRAIN, N_VALID, N_TEST = 7, 3000, 300, 500


def dedupe(rows: list[dict], exclude: set[str]) -> tuple[list[dict], dict]:
    """Keep the first row per normalised text; drop rows whose text is in `exclude`.

    Rows whose duplicates disagree on the label are dropped entirely (ambiguous labels)."""
    labels_by_key = collections.defaultdict(set)
    for r in rows:
        labels_by_key[normalize(r["text"])].add(r["label"])
    seen, kept = set(), []
    stats = {"input": len(rows), "duplicates": 0, "conflicting_labels": 0, "overlap_removed": 0}
    for r in rows:
        k = normalize(r["text"])
        if not k:
            continue
        if k in exclude:
            stats["overlap_removed"] += 1
            continue
        if len(labels_by_key[k]) > 1:
            stats["conflicting_labels"] += 1
            continue
        if k in seen:
            stats["duplicates"] += 1
            continue
        seen.add(k)
        kept.append(r)
    stats["kept"] = len(kept)
    return kept, stats


def counts(rows: list[dict]) -> dict:
    c = collections.Counter(r["label"] for r in rows)
    n = len(rows)
    return {"n": n, **{l: c.get(l, 0) for l in LABELS},
            "majority_share": round(max(c.values()) / n, 4) if n else 0}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--latest", action="store_true", help="use the newest dataset revisions instead of the pinned ones")
    ap.add_argument("--revision-main", default=REVISIONS[MAIN])
    ap.add_argument("--revision-collection", default=REVISIONS[COLLECTION])
    a = ap.parse_args()
    if a.latest:
        api = HfApi()
        rev_main, rev_coll = api.dataset_info(MAIN).sha, api.dataset_info(COLLECTION).sha
    else:
        rev_main, rev_coll = a.revision_main, a.revision_collection
    main_ds = load_dataset(MAIN, revision=rev_main)
    coll = load_dataset(COLLECTION, revision=rev_coll)["train"]

    to_rows = lambda ds, mapping, col: [{"text": r[col], "label": mapping[r["label" if col == "text" else "sentiment"]]}
                                        for r in ds]
    train_all = to_rows(main_ds["train"], MAIN_LABELS, "text")
    held_all = to_rows(main_ds["validation"], MAIN_LABELS, "text")

    # Label-mapping cross-check on texts present in both datasets.
    main_by_key = {normalize(r["text"]): r["label"] for r in train_all + held_all}
    agree = disagree = 0
    for r in coll:
        if r["url"].endswith("zeroshot/twitter-financial-news-sentiment"):
            k = normalize(r["tweet"])
            if k in main_by_key:
                if main_by_key[k] == COLLECTION_LABELS[r["sentiment"]]:
                    agree += 1
                else:
                    disagree += 1
    mapping_check = {"shared_texts": agree + disagree, "agree": agree, "disagree": disagree,
                     "agreement": round(agree / max(1, agree + disagree), 4)}
    assert mapping_check["agreement"] > 0.95, f"label mapping looks wrong: {mapping_check}"

    # Duplicates and leakage.
    train_d, s_train = dedupe(train_all, exclude=set())
    train_keys = {normalize(r["text"]) for r in train_d}
    held_d, s_held = dedupe(held_all, exclude=train_keys)

    rnd = random.Random(SEED)
    rnd.shuffle(train_d)
    rnd.shuffle(held_d)
    train, valid, test = train_d[:N_TRAIN], train_d[N_TRAIN:N_TRAIN + N_VALID], held_d[:N_TEST]

    fiqa_all = [{"text": r["tweet"], "label": COLLECTION_LABELS[r["sentiment"]]} for r in coll if r["url"] == FIQA_URL]
    fiqa, s_fiqa = dedupe(fiqa_all, exclude=train_keys | {normalize(r["text"]) for r in held_all})

    splits = {"train": train, "valid": valid, "test": test, "fiqa": fiqa}
    manifest = {
        "sources": {
            MAIN: {"revision": rev_main, "license": "MIT", "label_map": MAIN_LABELS},
            COLLECTION: {"revision": rev_coll, "license": "MIT", "label_map": COLLECTION_LABELS,
                         "subset": FIQA_URL},
        },
        "pinned": not a.latest and rev_main == REVISIONS[MAIN] and rev_coll == REVISIONS[COLLECTION],
        "seed": SEED,
        "label_mapping_check": mapping_check,
        "dedupe": {"train_split": s_train, "validation_split": s_held, "fiqa": s_fiqa},
        "full_split_counts": {"train": counts(train_all), "validation": counts(held_all)},
        "splits": {},
    }
    DATA.mkdir(parents=True, exist_ok=True)
    for name, rows in splits.items():
        path = DATA / f"{name}.jsonl"
        write_jsonl(path, [chat_example(r["text"], r["label"]) for r in rows])
        manifest["splits"][name] = {**counts(rows), "sha256": sha256(path)}
    (DATA / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps({k: manifest[k] for k in ("label_mapping_check", "dedupe", "splits")}, indent=2))


if __name__ == "__main__":
    main()
