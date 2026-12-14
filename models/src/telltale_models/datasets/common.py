"""Dataset example type, normalised-text hashing, balancing, deterministic splits, manifest."""

from __future__ import annotations

import hashlib
import json
import random
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

SPLITS = {"train": 0.70, "dev": 0.15, "heldout": 0.15}


@dataclass
class Example:
    question: str
    text: str
    label: str
    source: str
    extra: dict[str, Any] = field(default_factory=dict)
    soft: dict[str, float] | None = None  # soft label distribution; None = one-hot
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        """Dedup key: normalised text (+ extras) hash; same key never lands in two splits."""
        return text_hash(self.text + "\x1f" + json.dumps(self.extra, sort_keys=True))

    def to_json(self) -> dict[str, Any]:
        d = asdict(self)
        d["id"] = self.key[:16]
        return d

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Example:
        d = {k: v for k, v in d.items() if k != "id"}
        return cls(**d)


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"\s+", " ", text).strip()


def text_hash(text: str) -> str:
    return hashlib.sha256(normalise(text).encode("utf-8")).hexdigest()


def dedup(examples: list[Example]) -> list[Example]:
    """Drop repeats by normalised text hash; drop keys that appear with conflicting labels."""
    labels: dict[str, set[str]] = defaultdict(set)
    for ex in examples:
        labels[ex.key].add(ex.label)
    seen: set[str] = set()
    out: list[Example] = []
    for ex in examples:
        if ex.key in seen or len(labels[ex.key]) > 1:
            continue
        seen.add(ex.key)
        out.append(ex)
    return out


def balance(examples: list[Example], seed: int, cap: int | None = None) -> list[Example]:
    """Downsample every label to the smallest label count (optionally capped per label)."""
    by_label: dict[str, list[Example]] = defaultdict(list)
    for ex in examples:
        by_label[ex.label].append(ex)
    n = min(len(v) for v in by_label.values())
    if cap:
        n = min(n, cap)
    rng = random.Random(seed)
    out: list[Example] = []
    for label in sorted(by_label):
        items = sorted(by_label[label], key=lambda e: e.key)
        rng.shuffle(items)
        out.extend(items[:n])
    return out


def assign_split(key: str, seed: int) -> str:
    """Split from a seeded hash of the dedup key: deterministic and duplicate-safe."""
    h = int(hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    acc = 0.0
    for name, frac in SPLITS.items():
        acc += frac
        if h <= acc:
            return name
    return "heldout"


def split(examples: list[Example], seed: int) -> dict[str, list[Example]]:
    out: dict[str, list[Example]] = {name: [] for name in SPLITS}
    for ex in dedup(examples):
        out[assign_split(ex.key, seed)].append(ex)
    for name in out:
        out[name].sort(key=lambda e: e.key)
    return out


def write_jsonl(path: Path, examples: list[Example]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = "".join(json.dumps(ex.to_json(), sort_keys=True) + "\n" for ex in examples)
    path.write_text(data, encoding="utf-8")
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def read_jsonl(path: Path) -> list[Example]:
    return [
        Example.from_json(json.loads(line))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def label_counts(examples: list[Example]) -> dict[str, int]:
    return dict(sorted(Counter(ex.label for ex in examples).items()))
