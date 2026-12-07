"""Step 2: check and clean the data, then write the training files.

Checks (counts go to results/data-report.json, which is committed):
  - quality: empty or very short text, unknown labels
  - duplicates inside each split, after normalising (case, URLs, tickers' $, spacing)
  - conflicts: the same headline with two different labels (dropped: we can't know which is right)
  - overlap: training headlines that also appear in the held-out set (dropped from training;
    the held-out set is never changed, so every model is scored on the same rows)

Outputs (.cache/data, not committed: rebuilt from the pinned download):
  train.jsonl, valid.jsonl   chat format for mlx_lm.lora (system, user, assistant)
  heldout.jsonl              {id, text, label}: the test set every model is scored on
"""
from __future__ import annotations

import csv
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
LLMOPS = HERE.parent
RAW = LLMOPS / ".cache" / "data-raw"
OUT = LLMOPS / ".cache" / "data"
cfg = yaml.safe_load((HERE / "config.yaml").read_text())
LABELS = {int(k): v for k, v in cfg["dataset"]["labels"].items()}


def norm(text: str) -> str:
    t = re.sub(r"https?://\S+", " ", text.lower())
    t = re.sub(r"[$#@]", "", t)
    t = re.sub(r"[^a-z0-9%.,' ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip(" .")


def load(name: str) -> list[dict]:
    with open(RAW / name, newline="", encoding="utf-8") as f:
        return [{"text": r["text"].strip(), "label": r["label"].strip()} for r in csv.DictReader(f)]


def clean(rows: list[dict], split: str, report: dict) -> list[dict]:
    r = report[split] = {"rows_in": len(rows)}
    bad_label = [x for x in rows if not x["label"].isdigit() or int(x["label"]) not in LABELS]
    short = [x for x in rows if len(norm(x["text"]).split()) < 3]
    r["dropped_unknown_label"] = len(bad_label)
    r["dropped_too_short"] = len(short)
    drop = {id(x) for x in bad_label + short}
    rows = [x for x in rows if id(x) not in drop]

    by_key: dict[str, list[dict]] = defaultdict(list)
    for x in rows:
        by_key[norm(x["text"])].append(x)
    conflicts = {k for k, v in by_key.items() if len({x["label"] for x in v}) > 1}
    r["dropped_conflicting_labels"] = sum(len(by_key[k]) for k in conflicts)
    r["dropped_duplicates"] = sum(len(v) - 1 for k, v in by_key.items() if k not in conflicts)
    kept = [v[0] for k, v in by_key.items() if k not in conflicts]
    r["rows_out"] = len(kept)
    r["labels"] = dict(Counter(LABELS[int(x["label"])] for x in kept))
    return kept


def chat(x: dict) -> dict:
    return {"messages": [
        {"role": "system", "content": cfg["task"]["system"]},
        {"role": "user", "content": x["text"]},
        {"role": "assistant", "content": LABELS[int(x["label"])]},
    ]}


def main() -> None:
    report: dict = {"dataset": cfg["dataset"]["repo"], "revision": cfg["dataset"]["revision"]}
    train = clean(load(cfg["dataset"]["train_file"]), "train", report)
    held = clean(load(cfg["dataset"]["heldout_file"]), "heldout", report)

    held_keys = {norm(x["text"]) for x in held}
    overlap = [x for x in train if norm(x["text"]) in held_keys]
    train = [x for x in train if norm(x["text"]) not in held_keys]
    report["overlap_train_vs_heldout_dropped_from_train"] = len(overlap)
    report["overlap_examples"] = [x["text"][:120] for x in overlap[:5]]

    rng = random.Random(cfg["seed"])
    rng.shuffle(train)
    n_valid = round(len(train) * cfg["validation_fraction"])
    valid, train = train[:n_valid], train[n_valid:]
    report["final"] = {"train": len(train), "valid": len(valid), "heldout": len(held)}
    # Re-check after the split: nothing in train or valid may appear in held-out.
    assert not ({norm(x["text"]) for x in train + valid} & held_keys)

    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train", train), ("valid", valid)):
        with open(OUT / f"{name}.jsonl", "w") as f:
            f.writelines(json.dumps(chat(x)) + "\n" for x in rows)
    with open(OUT / "heldout.jsonl", "w") as f:
        for i, x in enumerate(held):
            f.write(json.dumps({"id": i, "text": x["text"], "label": LABELS[int(x["label"])]}) + "\n")

    (LLMOPS / "results").mkdir(exist_ok=True)
    (LLMOPS / "results" / "data-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
