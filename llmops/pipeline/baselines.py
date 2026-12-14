"""Step 3: non-LLM baselines, so every LLM result has a floor to beat.

- majority: always answer the most common training label (neutral);
- tfidf-logreg: TF-IDF word and character n-grams + logistic regression (class-balanced),
  trained on the same 3,000 training examples the LLMs get.
Scored on the same test sets with the same metrics as every other model.
"""
from __future__ import annotations

import collections
import json
import time

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, make_pipeline

from common import DATA, RESULTS, metrics, read_jsonl, text_and_label
from versions import versions


def load(split: str) -> tuple[list[str], list[str]]:
    pairs = [text_and_label(r) for r in read_jsonl(DATA / f"{split}.jsonl")]
    return [t for t, _ in pairs], [l for _, l in pairs]


def main() -> None:
    x_train, y_train = load("train")
    tests = {s: load(s) for s in ("test", "fiqa")}
    majority = collections.Counter(y_train).most_common(1)[0][0]

    model = make_pipeline(
        FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
        ]),
        LogisticRegression(max_iter=2000, C=4.0, class_weight="balanced"),
    )
    t0 = time.perf_counter()
    model.fit(x_train, y_train)
    train_s = time.perf_counter() - t0

    RESULTS.mkdir(parents=True, exist_ok=True)
    for name, predict in (("majority", lambda xs: [majority] * len(xs)), ("tfidf-logreg", model.predict)):
        out = {"name": name, "kind": "non-llm-baseline", "train_examples": len(x_train),
               "train_seconds": round(train_s, 2) if name != "majority" else 0, "results": {}}
        for split, (xs, ys) in tests.items():
            t0 = time.perf_counter()
            preds = list(predict(xs))
            ms = (time.perf_counter() - t0) * 1000 / len(xs)
            out["results"][split] = {**metrics(ys, preds), "latency_ms_per_item": round(ms, 4),
                                     "predictions": preds}
        out["versions"] = versions()
        (RESULTS / f"baseline-{name}.json").write_text(json.dumps(out, indent=2))
        print(name, {s: {k: r[k] for k in ("accuracy", "macro_f1")} for s, r in out["results"].items()})


if __name__ == "__main__":
    main()
