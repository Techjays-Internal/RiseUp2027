"""E01-T01: the scanner agent's golden set — cases, label validation, the dev/held-out split.

    uv run python -m telltale_evals.agent.dataset check   # validate every case
    uv run python -m telltale_evals.agent.dataset split   # (re)write split.yaml

A case = one row of ``evals/data/agent/dataset.yaml`` + the repo's ``GROUND_TRUTH.yaml``.
``load_cases`` rejects a malformed case with a ``DatasetError`` naming the case and the
problem (missing field, unknown category, bad ground truth, duplicate id, missing folder).

Split (``split.yaml``): stratified by difficulty × category; inside each stratum cases are
ordered by ``sha256(seed + id)`` and the first ``round(n × fraction)`` (largest remainder,
so the total hits ``fraction`` of the splittable cases) go to held-out. The 10 original
repos are always dev (they were written alongside the rules). Each case's content hash is
recorded so a held-out case edited after the split is detected (``verify_split``).
"""

from __future__ import annotations

import argparse
import hashlib
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from telltale_evals.agent.config import AGENT_DATA, E01Config
from telltale_evals.suite import REPO_ROOT

DATASET = AGENT_DATA / "dataset.yaml"
SPLIT = AGENT_DATA / "split.yaml"
CATEGORIES = ("adversarial", "layout", "async", "wrapper", "negative", "framework")
DIFFICULTIES = ("easy", "medium", "hard")
SOURCES = ("m07", "m14", "e01", "h03")
REQUIRED = ("id", "path", "framework", "category", "difficulty", "source", "licence")
_IGNORE = {".git", "__pycache__", ".pytest_cache", ".venv", ".telltale"}


class DatasetError(ValueError):
    """A malformed golden case (the message names the case and the problem)."""


@dataclass
class Case:
    id: str
    path: Path
    framework: str
    category: str
    difficulty: str
    source: str
    licence: str
    gt: dict[str, Any] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)

    @property
    def stratum(self) -> str:
        return f"{self.difficulty}/{self.category}"

    @property
    def expected(self) -> list[dict[str, Any]]:
        return list(self.gt.get("endpoints") or [])


def content_hash(root: Path) -> str:
    """sha256 over the case's files (relative path + bytes), stable across machines."""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if not p.is_file() or _IGNORE & set(rel.parts) or p.suffix == ".pyc":
            continue
        h.update(rel.as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


def validate_row(row: Any, index: int) -> Case:
    from telltale_scanner.discovery.groundtruth import (  # noqa: PLC0415
        GroundTruthError,
        load_ground_truth,
    )

    if not isinstance(row, dict):
        raise DatasetError(f"case #{index}: must be a mapping, got {type(row).__name__}")
    name = row.get("id") or f"#{index}"
    missing = [k for k in REQUIRED if not row.get(k)]
    if missing:
        raise DatasetError(f"case {name}: missing field(s) {', '.join(missing)}")
    if row["category"] not in CATEGORIES:
        raise DatasetError(
            f"case {name}: unknown category {row['category']!r} (one of {', '.join(CATEGORIES)})"
        )
    if row["difficulty"] not in DIFFICULTIES:
        raise DatasetError(
            f"case {name}: unknown difficulty {row['difficulty']!r} "
            f"(one of {', '.join(DIFFICULTIES)})"
        )
    if row["source"] not in SOURCES:
        raise DatasetError(f"case {name}: unknown source {row['source']!r}")
    root = Path(row["path"])
    root = root if root.is_absolute() else REPO_ROOT / root
    if not root.is_dir():
        raise DatasetError(f"case {name}: folder not found: {row['path']}")
    try:
        gt = load_ground_truth(root)
    except GroundTruthError as exc:
        raise DatasetError(f"case {name}: bad ground truth: {exc}") from None
    return Case(
        id=str(row["id"]),
        path=root,
        framework=str(row["framework"]),
        category=row["category"],
        difficulty=row["difficulty"],
        source=row["source"],
        licence=str(row["licence"]),
        gt=gt,
        tags=list(row.get("tags") or []),
    )


def load_cases(path: Path = DATASET) -> list[Case]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise DatasetError(f"{path}: unreadable ({exc})") from None
    rows = (data or {}).get("cases") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise DatasetError(f"{path}: needs a `cases:` list")
    cases = [validate_row(r, i) for i, r in enumerate(rows)]
    dup = [k for k, n in Counter(c.id for c in cases).items() if n > 1]
    if dup:
        raise DatasetError(f"duplicate case id(s): {', '.join(dup)}")
    return cases


def _order_key(seed: str, case_id: str) -> str:
    return hashlib.sha256(f"{seed}|{case_id}".encode()).hexdigest()


def make_split(
    cases: list[Case], *, fraction: float, seed: str, always_dev: list[str]
) -> dict[str, Any]:
    pinned = {c.id for c in cases if c.id.split("/", 1)[0] in always_dev}
    pool = [c for c in cases if c.id not in pinned]
    strata: dict[str, list[Case]] = defaultdict(list)
    for c in pool:
        strata[c.stratum].append(c)
    want_total = round(len(pool) * fraction)
    quotas = {k: len(v) * fraction for k, v in strata.items()}
    alloc = {k: math.floor(q) for k, q in quotas.items()}
    rest = sorted(quotas, key=lambda k: (-(quotas[k] - alloc[k]), _order_key(seed, k)))
    for k in rest[: max(0, want_total - sum(alloc.values()))]:
        alloc[k] += 1
    held: set[str] = set()
    for k, members in strata.items():
        ordered = sorted(members, key=lambda c: _order_key(seed, c.id))
        held |= {c.id for c in ordered[: alloc[k]]}
    rows = {
        c.id: {
            "split": "heldout" if c.id in held else "dev",
            "stratum": c.stratum,
            "framework": c.framework,
            "sha256": content_hash(c.path),
        }
        for c in sorted(cases, key=lambda c: c.id)
    }
    return {
        "seed": seed,
        "fraction": fraction,
        "always_dev": always_dev,
        "counts": dict(Counter(r["split"] for r in rows.values())),
        "cases": rows,
    }


def load_split(path: Path = SPLIT) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def verify_split(cases: list[Case], split: dict[str, Any]) -> list[str]:
    """Problems: a case missing from the split, or a held-out case whose files changed."""
    problems = []
    rows = split["cases"]
    for c in cases:
        r = rows.get(c.id)
        if r is None:
            problems.append(f"{c.id}: not in split.yaml (run `dataset split`)")
        elif r["split"] == "heldout" and r["sha256"] != content_hash(c.path):
            problems.append(f"{c.id}: held-out case changed after the split")
    return problems


def cases_for(split_name: str, path: Path = DATASET) -> list[Case]:
    cases = load_cases(path)
    rows = load_split()["cases"]
    return [c for c in cases if rows.get(c.id, {}).get("split") == split_name]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="telltale_evals.agent.dataset")
    ap.add_argument("cmd", choices=["check", "split"])
    args = ap.parse_args(argv)
    cases = load_cases()
    print(f"{len(cases)} cases, {sum(len(c.expected) for c in cases)} labelled endpoints")
    print("  by category:", dict(Counter(c.category for c in cases)))
    print("  by difficulty:", dict(Counter(c.difficulty for c in cases)))
    if args.cmd == "split":
        cfg = E01Config.load().split
        sp = make_split(
            cases,
            fraction=float(cfg["heldout_fraction"]),
            seed=str(cfg["seed"]),
            always_dev=list(cfg["always_dev"]),
        )
        header = "# E01-T01 dev/held-out split (generated by `python -m telltale_evals.agent."
        header += "dataset split`; do not edit by hand).\n"
        SPLIT.write_text(header + yaml.safe_dump(sp, sort_keys=False), encoding="utf-8")
        print("  split:", sp["counts"])
    elif SPLIT.is_file():
        problems = verify_split(cases, load_split())
        for p in problems:
            print("  PROBLEM", p)
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
