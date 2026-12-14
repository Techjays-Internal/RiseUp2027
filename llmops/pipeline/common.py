"""Shared definitions for the Week 2 LLMOps pipeline: labels, prompt, text normalisation and metrics.

Every model (non-LLM baselines, local fine-tuned models, hosted Bedrock models) is scored with the
same functions so the comparison is like for like.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

LABELS = ("bearish", "bullish", "neutral")
SYSTEM = ("You classify the sentiment of finance news headlines and tweets for investors. "
          "Answer with exactly one word: bearish, bullish or neutral.")

ROOT = Path(__file__).resolve().parent.parent          # llmops/
REPO = ROOT.parent                                      # repository root
DATA = ROOT / "data"                                    # git-ignored (except data/manifest.json)
RESULTS = ROOT / "results"                              # tracked

_URL = re.compile(r"https?://\S+")
_NON_WORD = re.compile(r"[^a-z0-9$ ]+")
_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Normalised form used to find exact and near duplicates (case, URLs, punctuation, spacing)."""
    t = _URL.sub(" ", text.lower())
    t = _NON_WORD.sub(" ", t)
    return _SPACES.sub(" ", t).strip()


def parse_label(answer: str) -> str | None:
    """Map a model answer to a label. Thinking blocks are ignored; the first label word wins."""
    a = re.sub(r"<think>.*?</think>", " ", answer or "", flags=re.S).lower()
    found = [(a.find(l), l) for l in LABELS if l in a]
    return min(found)[1] if found else None


def chat_example(text: str, label: str, assistant_prefix: str = "") -> dict:
    return {"messages": [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": text.strip()},
        {"role": "assistant", "content": assistant_prefix + label},
    ]}


def read_jsonl(path: Path) -> list[dict]:
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def sha256(path: Path) -> str:
    """Hex sha256 of a file, read in chunks (GGUF files are several GB)."""
    from registry import file_sha256  # local import: registry imports only the standard library
    return file_sha256(Path(path))


def rel(path: str | Path) -> str:
    """Repository-relative POSIX path for anything written into a tracked result file.

    Paths outside the repository (Hugging Face cache, llama.cpp checkout) are shown relative to the home
    directory as ``~/...`` so no machine-specific absolute path is ever committed."""
    p = Path(path).expanduser().resolve()
    for base, prefix in ((REPO, ""), (Path.home().resolve(), "~/")):
        try:
            return prefix + p.relative_to(base).as_posix()
        except ValueError:
            continue
    return p.name


def text_and_label(example: dict) -> tuple[str, str]:
    """(user text, gold label) from a chat-format example."""
    msgs = example["messages"]
    return msgs[1]["content"], parse_label(msgs[2]["content"])


# ---------------------------------------------------------------- metrics

def metrics(gold: list[str], pred: list[str | None]) -> dict:
    """Accuracy, macro F1, per-class precision/recall/F1, invalid answers and confusion matrix.

    An invalid answer (None) counts as wrong for every class.
    """
    assert len(gold) == len(pred) and gold, "gold and pred must be non-empty and the same length"
    n = len(gold)
    per_class = {}
    for c in LABELS:
        tp = sum(1 for g, p in zip(gold, pred) if g == c and p == c)
        fp = sum(1 for g, p in zip(gold, pred) if g != c and p == c)
        fn = sum(1 for g, p in zip(gold, pred) if g == c and p != c)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per_class[c] = {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4),
                        "support": tp + fn}
    present = [c for c in LABELS if per_class[c]["support"] > 0]
    acc = sum(1 for g, p in zip(gold, pred) if g == p) / n
    lo, hi = wilson(acc, n)
    return {
        "n": n,
        "accuracy": round(acc, 4),
        "accuracy_ci95": [round(lo, 4), round(hi, 4)],
        "macro_f1": round(sum(per_class[c]["f1"] for c in present) / len(present), 4),
        "invalid_answers": sum(1 for p in pred if p is None),
        "per_class": per_class,
        "confusion": {g: {p: sum(1 for x, y in zip(gold, pred) if x == g and y == p)
                          for p in (*LABELS, None)} for g in LABELS},
    }


def wilson(p: float, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion."""
    if n == 0:
        return 0.0, 0.0
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def mcnemar(a_correct: list[bool], b_correct: list[bool]) -> dict:
    """Exact McNemar test (two-sided binomial on the discordant pairs) for two models on the same items."""
    assert len(a_correct) == len(b_correct)
    b = sum(1 for x, y in zip(a_correct, b_correct) if x and not y)   # only A right
    c = sum(1 for x, y in zip(a_correct, b_correct) if y and not x)   # only B right
    n = b + c
    if n == 0:
        return {"only_a": 0, "only_b": 0, "p_value": 1.0}
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return {"only_a": b, "only_b": c, "p_value": round(min(1.0, 2 * tail), 6)}


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * q / 100
    f, c = math.floor(k), math.ceil(k)
    return s[f] if f == c else s[f] + (s[c] - s[f]) * (k - f)
