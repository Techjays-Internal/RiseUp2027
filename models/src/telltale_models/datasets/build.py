"""Build all three datasets with deterministic 70/15/15 splits and a hash manifest.

    uv run python -m telltale_models.datasets.build [--seed 13] [--out models/datasets/build]

Writes ``<out>/<question>/{train,dev,heldout}.jsonl`` and ``<out>/manifest.json`` (file
SHA-256, counts, label counts, sources). ``--no-public`` skips the downloaded public sets.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any

from telltale_models.datasets import admission, injection, tamper
from telltale_models.datasets.common import (
    Example,
    balance,
    dedup,
    label_counts,
    split,
    write_jsonl,
)
from telltale_models.datasets.sources import MODELS_DIR, require

DEFAULT_OUT = MODELS_DIR / "datasets" / "build"
COMMITTED_MANIFEST = MODELS_DIR / "datasets" / "manifest.json"

# Modest sizes so a first fine-tune finishes on a laptop (M05-Q3).
SIZES = {"injection": 1500, "test_tamper": 1300, "admission": 600}


def build_question(
    question: str, seed: int, sizes: dict[str, int], public: bool, cache_dir: Path | None
) -> list[Example]:
    if question == "injection":
        examples = injection.generate(sizes["injection"], seed)
        if public:
            examples += injection.public(cache_dir, seed=seed)
    elif question == "test_tamper":
        examples = tamper.generate(n_procedural=max(sizes["test_tamper"] // 9, 4), seed=seed)
        # unittest style (D-15), balanced on its own so the pytest examples stay as before.
        ut_cap = max(sizes["test_tamper"] // 2, 2)
        ut = tamper.generate_unittest(n_procedural=max(ut_cap // 6, 4), seed=seed)
        examples = balance(dedup(examples), seed, cap=sizes[question])
        examples += balance(dedup(ut), seed, cap=ut_cap)
        for src in sorted({ex.source for ex in examples}):
            require(src)
        return dedup(examples)
    elif question == "admission":
        examples = admission.generate(sizes["admission"], seed)
    else:
        raise ValueError(question)
    for src in sorted({ex.source for ex in examples}):
        require(src)  # every example comes from a recorded, permissively licensed source
    return balance(dedup(examples), seed, cap=sizes[question])


def drop_heldout_collisions(
    parts: dict[str, list[Example]], max_bits: int = 3, min_words: int = 8
) -> dict[str, int]:
    """H02 (D-22): remove train/dev rows that are exact or near copies (64-bit simhash within
    ``max_bits``, ``min_words``+ words) of a held-out row, so templated items can't sit on both
    sides (the admission template collisions H01 found). The held-out split is never changed."""
    from telltale_models.datasets.common import normalise  # noqa: PLC0415
    from telltale_models.datasets.realistic import simhash  # noqa: PLC0415

    held = parts.get("heldout", [])
    exact = {normalise(ex.text) for ex in held}
    sims = [simhash(ex.text) for ex in held if len(normalise(ex.text).split()) >= min_words]
    dropped: dict[str, int] = {}
    for name in ("train", "dev"):
        kept = []
        for ex in parts.get(name, []):
            norm = normalise(ex.text)
            near = False
            if norm not in exact and len(norm.split()) >= min_words:
                h = simhash(ex.text)
                near = any(bin(h ^ k).count("1") <= max_bits for k in sims)
            if norm in exact or near:
                continue
            kept.append(ex)
        dropped[name] = len(parts.get(name, [])) - len(kept)
        parts[name] = kept
    return dropped


def build(
    out: Path = DEFAULT_OUT,
    seed: int = 13,
    sizes: dict[str, int] | None = None,
    public: bool = True,
    cache_dir: Path | None = None,
    questions: tuple[str, ...] = ("injection", "test_tamper", "admission"),
) -> dict[str, Any]:
    sizes = {**SIZES, **(sizes or {})}
    if out.exists():
        shutil.rmtree(out)
    manifest: dict[str, Any] = {"seed": seed, "sizes": sizes, "public": public, "questions": {}}
    for q in questions:
        examples = build_question(q, seed, sizes, public, cache_dir)
        parts = split(examples, seed)
        collisions = drop_heldout_collisions(parts)
        entry: dict[str, Any] = {
            "labels": label_counts(examples),
            "sources": sorted({ex.source for ex in examples}),
            "splits": {},
            "heldout_collisions_removed": collisions,
        }
        for name, items in parts.items():
            rel = f"{q}/{name}.jsonl"
            sha = write_jsonl(out / rel, items)
            entry["splits"][name] = {
                "file": rel,
                "sha256": sha,
                "count": len(items),
                "labels": label_counts(items),
            }
        manifest["questions"][q] = entry
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build M05 datasets")
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--no-public", action="store_true")
    ap.add_argument("--no-commit-manifest", action="store_true")
    args = ap.parse_args(argv)
    manifest = build(args.out, args.seed, public=not args.no_public)
    if not args.no_commit_manifest and args.out == DEFAULT_OUT:
        shutil.copy2(args.out / "manifest.json", COMMITTED_MANIFEST)
    for q, entry in manifest["questions"].items():
        counts = {k: v["count"] for k, v in entry["splits"].items()}
        print(f"{q:12s} labels={entry['labels']} splits={counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
