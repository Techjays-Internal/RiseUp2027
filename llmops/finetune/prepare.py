"""Prepare a public finance dataset for LoRA fine-tuning with MLX-LM.

Dataset: zeroshot/twitter-financial-news-sentiment (MIT licence): finance-related tweets labelled
0 = bearish, 1 = bullish, 2 = neutral. Writes chat-format JSONL to data/{train,valid,test}.jsonl.
The test set comes from the dataset's own validation split, so it is never seen in training.
"""
import json
import random
from pathlib import Path

from datasets import load_dataset

LABELS = {0: "bearish", 1: "bullish", 2: "neutral"}
SYSTEM = ("You classify the sentiment of finance news headlines and tweets for investors. "
          "Answer with exactly one word: bearish, bullish or neutral.")
SEED, N_TRAIN, N_VALID, N_TEST = 7, 3000, 300, 500


def example(text: str, label: int) -> dict:
    return {"messages": [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": text.strip()},
        {"role": "assistant", "content": LABELS[label]},
    ]}


def main() -> None:
    ds = load_dataset("zeroshot/twitter-financial-news-sentiment")
    rnd = random.Random(SEED)
    train = list(ds["train"])
    rnd.shuffle(train)
    held = list(ds["validation"])
    rnd.shuffle(held)
    out = Path(__file__).parent / "data"
    out.mkdir(exist_ok=True)
    splits = {"train": train[:N_TRAIN], "valid": train[N_TRAIN:N_TRAIN + N_VALID], "test": held[:N_TEST]}
    for name, rows in splits.items():
        with open(out / f"{name}.jsonl", "w") as f:
            for r in rows:
                f.write(json.dumps(example(r["text"], r["label"])) + "\n")
        counts = {LABELS[k]: sum(1 for r in rows if r["label"] == k) for k in LABELS}
        print(f"{name}: {len(rows)} examples {counts}")


if __name__ == "__main__":
    main()
