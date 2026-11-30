"""Evaluate a model (optionally with a LoRA adapter) on data/test.jsonl: accuracy, macro-F1,
per-class recall, invalid answers and latency per request. Writes results/<name>.json.

Usage: python evaluate.py --name base
       python evaluate.py --name finetuned --adapter adapters
"""
import argparse
import json
import statistics
import time
from pathlib import Path

from mlx_lm import generate, load
from mlx_lm.sample_utils import make_sampler

MODEL = "mlx-community/Qwen2.5-0.5B-Instruct-4bit"
LABELS = ["bearish", "bullish", "neutral"]


def parse(answer: str) -> str:
    a = answer.strip().lower()
    for label in LABELS:
        if a.startswith(label):
            return label
    for label in LABELS:  # tolerate a short preamble ("Sentiment: bullish")
        if label in a.split()[:4] if a else False:
            return label
    return "invalid"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    model, tok = load(args.model, adapter_path=args.adapter)
    sampler = make_sampler(temp=0.0)
    rows = [json.loads(line) for line in open(Path(__file__).parent / "data" / "test.jsonl")]
    if args.limit:
        rows = rows[: args.limit]

    preds, golds, lat = [], [], []
    for r in rows:
        msgs, gold = r["messages"][:-1], r["messages"][-1]["content"]
        prompt = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
        t0 = time.perf_counter()
        out = generate(model, tok, prompt=prompt, max_tokens=4, sampler=sampler, verbose=False)
        lat.append((time.perf_counter() - t0) * 1000)
        preds.append(parse(out))
        golds.append(gold)

    n = len(rows)
    acc = sum(p == g for p, g in zip(preds, golds)) / n
    f1s, recall = [], {}
    for c in LABELS:
        tp = sum(p == c and g == c for p, g in zip(preds, golds))
        fp = sum(p == c and g != c for p, g in zip(preds, golds))
        fn = sum(p != c and g == c for p, g in zip(preds, golds))
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        recall[c] = round(rec, 3)
        f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    res = {
        "name": args.name, "model": args.model, "adapter": args.adapter, "n": n,
        "accuracy": round(acc, 3), "macro_f1": round(sum(f1s) / len(f1s), 3), "recall": recall,
        "invalid_answers": preds.count("invalid"),
        "latency_ms_p50": round(statistics.median(lat), 1),
        "latency_ms_p95": round(sorted(lat)[int(0.95 * (n - 1))], 1),
    }
    Path(__file__).parent.joinpath("results").mkdir(exist_ok=True)
    with open(Path(__file__).parent / "results" / f"{args.name}.json", "w") as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
