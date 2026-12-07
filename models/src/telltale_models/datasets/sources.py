"""License-checked dataset sources. Every source must be recorded in ``SOURCES.md``."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MODELS_DIR = Path(__file__).resolve().parents[3]
SOURCES_MD = MODELS_DIR / "datasets" / "SOURCES.md"
PERMISSIVE = {"apache-2.0", "mit", "bsd-2-clause", "bsd-3-clause", "cc-by-4.0", "cc0-1.0"}


class LicenseError(RuntimeError):
    """A dataset source has no recorded (permissive) license."""


@dataclass(frozen=True)
class Source:
    id: str
    kind: str
    location: str
    revision: str
    license: str


def load_sources(path: Path = SOURCES_MD) -> dict[str, Source]:
    sources: dict[str, Source] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 5 or cells[0] in {"id", ""} or re.fullmatch(r"-+", cells[0]):
            continue
        sources[cells[0]] = Source(cells[0], cells[1], cells[2], cells[3], cells[4].lower())
    return sources


def require(source_id: str, path: Path = SOURCES_MD) -> Source:
    """Return the recorded source or raise ``LicenseError``."""
    src = load_sources(path).get(source_id)
    if src is None:
        raise LicenseError(f"dataset source {source_id!r} is not recorded in {path.name}")
    if not src.license or src.license not in PERMISSIVE:
        raise LicenseError(
            f"dataset source {source_id!r} has license {src.license!r}; "
            f"allowed: {', '.join(sorted(PERMISSIVE))}"
        )
    return src


def load_hf_rows(
    source_id: str, cache_dir: Path | None = None, path: Path = SOURCES_MD
) -> list[dict[str, Any]]:
    """Download (pinned revision) and read every parquet split of a recorded HF dataset."""
    src = require(source_id, path)
    if src.kind != "hf-dataset":
        raise ValueError(f"{source_id} is not an hf-dataset source")
    import pyarrow.parquet as pq
    from huggingface_hub import HfApi, hf_hub_download

    files = [
        f
        for f in HfApi().list_repo_files(src.location, repo_type="dataset", revision=src.revision)
        if f.endswith(".parquet")
    ]
    rows: list[dict[str, Any]] = []
    for f in sorted(files):
        local = hf_hub_download(
            src.location,
            f,
            repo_type="dataset",
            revision=src.revision,
            cache_dir=str(cache_dir) if cache_dir else None,
        )
        for row in pq.read_table(local).to_pylist():
            row["_file"] = f
            rows.append(row)
    return rows
